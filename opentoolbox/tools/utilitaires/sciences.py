"""Maths et sciences : arithmétique (PGCD, facteurs premiers, combinaisons, 2nd degré), statistiques d'une série,
code couleur des résistances, petits calculs de physique, lever et coucher du soleil, phase de la Lune.

Les calculs sont des fonctions pures, testées dans tests/calculs_test.py."""
from __future__ import annotations

import cmath
import datetime as dt
import math
import re
import statistics

from ...core import Opt, ToolError
from .. import register
from ..texte.essentiels import GeneratorTool, TransformTool
from .essentiels import fmt_num
from ...i18n import N_, tr

CAT = "Utilitaires"


def n(x: float, dec: int = 2) -> str:
    return fmt_num(round(x, dec))


def parse_numbers(text: str) -> list[float]:
    """Nombres séparés par des espaces, des points-virgules ou des retours à la ligne ; la virgule est décimale."""
    out = []
    for tok in re.split(r"[\s;]+", text.strip()):
        if not tok:
            continue
        try:
            v = float(tok.replace(",", "."))
        except ValueError:
            raise ToolError(tr("ce n'est pas un nombre : {s}", s=tok)) from None
        if not math.isfinite(v):  # « 1e309 », « inf », « nan »
            raise ToolError(tr("ce n'est pas un nombre : {s}", s=tok))
        out.append(v)
    return out


# --------------------------------------------------------------------------- arithmétique


def gcd_lcm(nums: list[int]) -> tuple[int, int]:
    return math.gcd(*nums), math.lcm(*nums)


def prime_factors(x: int) -> list[tuple[int, int]]:
    """Décomposition en facteurs premiers : [(premier, exposant)…]."""
    res, p = [], 2
    while p * p <= x:
        k = 0
        while x % p == 0:
            x //= p
            k += 1
        if k:
            res.append((p, k))
        p += 1 if p == 2 else 2
    if x > 1:
        res.append((x, 1))
    return res


def quadratic(a: float, b: float, c: float) -> tuple[float, list[complex]]:
    """Discriminant et racines de ax² + bx + c = 0 (a ≠ 0)."""
    d = b * b - 4 * a * c
    if d == 0:
        return d, [complex(-b / (2 * a))]
    r = cmath.sqrt(d)
    return d, [(-b - r) / (2 * a), (-b + r) / (2 * a)]


SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
MAX_FACTOR = 10 ** 13


def _ints(text: str) -> list[int]:
    vals = parse_numbers(text)
    if not vals or any(v != int(v) or v < 1 for v in vals):
        raise ToolError(tr("saisissez des nombres entiers positifs, séparés par des espaces."))
    return [int(v) for v in vals]


def _cplx(z: complex) -> str:
    if abs(z.imag) < 1e-12:
        return n(z.real, 6)
    return f"{n(z.real, 6)} {'+' if z.imag > 0 else '−'} {n(abs(z.imag), 6)} i"


@register
class Arithmetic(GeneratorTool):
    id = "arithmetic"
    name = "Arithmétique : PGCD, nombres premiers, équations"
    category = CAT
    description = ("PGCD et PPCM, décomposition en facteurs premiers, combinaisons et arrangements, résolution "
                   "d'une équation du second degré (racines réelles ou complexes).")
    keywords = "pgcd ppcm gcd lcm premier facteurs décomposition combinaison arrangement factorielle équation second degré discriminant maths"
    options = [
        Opt("mode", "Calcul", "choice", "gcd", [("gcd", "PGCD et PPCM"), ("factors", "Facteurs premiers"),
                                                 ("comb", "Combinaisons et arrangements"),
                                                 ("quad", "Équation du second degré")]),
        Opt("nums", "Nombres", "str", "84 36 120", visible_if=("mode", ("gcd", "factors")),
            help="Entiers séparés par des espaces."),
        Opt("n", "n (éléments)", "int", 49, minimum=0, maximum=10_000, visible_if=("mode", ("comb",))),
        Opt("k", "k (choisis)", "int", 6, minimum=0, maximum=10_000, visible_if=("mode", ("comb",))),
        Opt("a", "a", "float", 1, minimum=-1e9, maximum=1e9, visible_if=("mode", ("quad",))),
        Opt("b", "b", "float", -3, minimum=-1e9, maximum=1e9, visible_if=("mode", ("quad",))),
        Opt("c", "c", "float", 2, minimum=-1e9, maximum=1e9, visible_if=("mode", ("quad",))),
    ]

    def generate(self, o):
        m = o["mode"]
        if m == "gcd":
            nums = _ints(o["nums"])
            g, l = gcd_lcm(nums)
            return "\n".join([tr("PGCD : {v}", v=g), tr("PPCM : {v}", v=l)]
                             + ([tr("Ces nombres sont premiers entre eux.")] if g == 1 and len(nums) > 1 else []))
        if m == "factors":
            lines = []
            for x in _ints(o["nums"]):
                if x > MAX_FACTOR:
                    raise ToolError(tr("nombre trop grand (maximum 10¹³) : {v}", v=x))
                f = prime_factors(x)
                expr = " × ".join(f"{p}{str(k).translate(SUP) if k > 1 else ''}" for p, k in f) or "1"
                lines.append(f"{x} = {expr}" + (f"  ({tr('premier')})" if f == [(x, 1)] else ""))
            return "\n".join(lines)
        if m == "comb":
            nn, k = o["n"], o["k"]
            if k > nn:
                raise ToolError(tr("k ne peut pas dépasser n."))

            def big(v: int) -> str:
                s = str(v)
                return s if len(s) <= 60 else tr("{head}… ({d} chiffres)", head=s[:20], d=len(s))
            return "\n".join([
                tr("Combinaisons C({n}, {k}) : {v}  (ordre indifférent, ex. une grille de loto)", n=nn, k=k,
                   v=big(math.comb(nn, k))),
                tr("Arrangements A({n}, {k}) : {v}  (l'ordre compte, ex. un podium)", n=nn, k=k,
                   v=big(math.perm(nn, k))),
                tr("Avec répétition : {v}  (ex. un code à {k} chiffres parmi {n})", n=nn, k=k, v=big(nn ** k)),
                f"{nn}! = {big(math.factorial(nn))}",
            ])
        a, b, c = o["a"], o["b"], o["c"]
        if a == 0:
            if b == 0:
                return tr("Aucune solution.") if c else tr("Tous les nombres sont solutions.")
            return tr("Équation du premier degré : x = {x}", x=n(-c / b, 6))
        d, roots = quadratic(a, b, c)
        head = [f"{n(a, 6)}x² {'+' if b >= 0 else '−'} {n(abs(b), 6)}x {'+' if c >= 0 else '−'} {n(abs(c), 6)} = 0",
                tr("Discriminant Δ = {d}", d=n(d, 6))]
        if d > 0:
            return "\n".join(head + [tr("Deux solutions réelles :")] + [f"  x{i + 1} = {_cplx(r)}"
                                                                         for i, r in enumerate(roots)])
        if d == 0:
            return "\n".join(head + [tr("Une solution double : x = {x}", x=_cplx(roots[0]))])
        return "\n".join(head + [tr("Pas de solution réelle ; deux solutions complexes :")]
                         + [f"  x{i + 1} = {_cplx(r)}" for i, r in enumerate(roots)])


# --------------------------------------------------------------------------- statistiques


def stats_summary(vals: list[float]) -> dict:
    s = {"count": len(vals), "sum": math.fsum(vals), "min": min(vals), "max": max(vals),
         "mean": statistics.fmean(vals), "median": statistics.median(vals)}
    s["range"] = s["max"] - s["min"]
    s["pstdev"] = statistics.pstdev(vals)
    s["stdev"] = statistics.stdev(vals) if len(vals) > 1 else 0.0
    s["q1"], _, s["q3"] = statistics.quantiles(vals, n=4, method="inclusive") if len(vals) > 1 else (vals[0],) * 3
    modes = statistics.multimode(vals)
    s["modes"] = modes if len(modes) < len(set(vals)) else []  # toutes les valeurs une fois : pas de mode
    return s


@register
class Statistics(TransformTool):
    id = "stats"
    name = "Statistiques d'une série"
    category = CAT
    description = ("Moyenne, médiane, mode, quartiles, écart-type et étendue d'une liste de nombres (notes, mesures, "
                   "dépenses…), à coller depuis un tableur.")
    keywords = "statistiques moyenne médiane mode quartile écart-type variance série notes maths"
    placeholder = "Collez des nombres séparés par des espaces ou des retours à la ligne (virgule décimale acceptée)…"
    monospace = False

    def transform(self, text, o):
        vals = parse_numbers(text)
        if not vals:
            return ""
        try:
            s = stats_summary(vals)
        except OverflowError:
            raise ToolError(tr("nombres trop grands pour être calculés.")) from None
        rows = [
            (N_("Nombre de valeurs"), str(s["count"])), (N_("Somme"), n(s["sum"], 6)),
            (N_("Minimum"), n(s["min"], 6)), (N_("Maximum"), n(s["max"], 6)), (N_("Étendue"), n(s["range"], 6)),
            (N_("Moyenne"), n(s["mean"], 6)), (N_("Médiane"), n(s["median"], 6)),
            (N_("Mode"), " ; ".join(n(v, 6) for v in s["modes"]) or "—"),
            (N_("1er quartile (Q1)"), n(s["q1"], 6)), (N_("3e quartile (Q3)"), n(s["q3"], 6)),
            (N_("Écart-type (population)"), n(s["pstdev"], 6)), (N_("Écart-type (échantillon)"), n(s["stdev"], 6)),
            (N_("Variance (population)"), n(s["pstdev"] ** 2, 6)),
        ]
        if s["mean"]:
            rows.append((N_("Coefficient de variation"), f"{n(s['pstdev'] / abs(s['mean']) * 100, 2)} %"))
        return "\n".join(f"{tr(k)} : {v}" for k, v in rows)


# --------------------------------------------------------------------------- résistances

COLORS = [N_("noir"), N_("marron"), N_("rouge"), N_("orange"), N_("jaune"), N_("vert"), N_("bleu"), N_("violet"),
          N_("gris"), N_("blanc")]
MULT = {**{c: 10 ** i for i, c in enumerate(COLORS)}, N_("or"): 0.1, N_("argent"): 0.01}
TOLERANCE = {N_("marron"): 1, N_("rouge"): 2, N_("vert"): 0.5, N_("bleu"): 0.25, N_("violet"): 0.1, N_("gris"): 0.05,
             N_("or"): 5, N_("argent"): 10, N_("aucune"): 20}


def parse_ohms(s: str) -> float:
    """« 4.7k », « 4k7 », « 2,2 MΩ », « 470R », « 1 ohm » → valeur en ohms."""
    t = re.sub(r"\s|Ω|ohms?", "", s, flags=re.I).replace(",", ".")
    m = re.fullmatch(r"(\d+)([rkmg])(\d+)", t, re.I)  # notation des schémas : 4k7, 4R7
    if m:
        t = f"{m[1]}.{m[3]}{m[2]}"
    m = re.fullmatch(r"(\d+(?:\.\d*)?|\.\d+)([rkmg]?)", t, re.I)
    if not m:
        raise ToolError(tr("valeur de résistance non reconnue : {s}", s=s))
    return float(m.group(1)) * {"": 1, "r": 1, "k": 1e3, "m": 1e6, "g": 1e9}[m.group(2).lower()]


def ohms_text(v: float) -> str:
    for lim, suf in ((1e9, " GΩ"), (1e6, " MΩ"), (1e3, " kΩ")):
        if v >= lim:
            return n(v / lim, 3) + suf
    return n(v, 3) + " Ω"


def resistor_bands(value: float, digits: int) -> tuple[list[str], float]:
    """Couleurs des chiffres significatifs et du multiplicateur, et la valeur réellement codée (arrondie)."""
    if value <= 0:
        raise ToolError(tr("la valeur doit être positive."))
    exp = max(math.floor(math.log10(value)) - (digits - 1), -2)
    sig = round(value / 10 ** exp)
    if sig >= 10 ** digits:
        sig, exp = round(sig / 10), exp + 1
    if exp > 9:
        raise ToolError(tr("valeur trop grande pour un code couleur."))
    mult = next(c for c, m in MULT.items() if math.isclose(m, 10 ** exp))
    return [COLORS[int(d)] for d in str(sig).zfill(digits)] + [mult], sig * 10 ** exp


@register
class Resistor(GeneratorTool):
    id = "resistor"
    name = "Code couleur des résistances"
    category = CAT
    description = "Trouve la valeur d'une résistance à partir de ses anneaux de couleur (4 ou 5 anneaux), ou les couleurs d'une valeur."
    keywords = "résistance code couleur anneaux ohm électronique kiloohm composant bandes"
    options = [
        Opt("mode", "Sens", "choice", "colors4", [("colors4", "Couleurs → valeur (4 anneaux)"),
                                                   ("colors5", "Couleurs → valeur (5 anneaux)"),
                                                   ("value", "Valeur → couleurs")]),
        Opt("value", "Valeur", "str", "4k7", visible_if=("mode", ("value",)), help="Exemples : 470, 4k7, 2,2 M"),
        Opt("b1", "1er anneau", "choice", N_("jaune"), COLORS[1:], visible_if=("mode", ("colors4", "colors5"))),
        Opt("b2", "2e anneau", "choice", N_("violet"), COLORS, visible_if=("mode", ("colors4", "colors5"))),
        Opt("b3", "3e anneau (chiffre)", "choice", N_("noir"), COLORS, visible_if=("mode", ("colors5",))),
        Opt("mult", "Multiplicateur", "choice", N_("rouge"), list(MULT), visible_if=("mode", ("colors4", "colors5"))),
        Opt("tol", "Tolérance", "choice", N_("or"), list(TOLERANCE), visible_if=("mode", ("colors4", "colors5"))),
    ]

    def generate(self, o):
        if o["mode"] == "value":
            v = parse_ohms(o["value"])
            lines = []
            for digits in (2, 3):
                bands, real = resistor_bands(v, digits)
                names = " – ".join(tr(c) for c in bands)
                lines.append(tr("{k} anneaux : {names} – {tol}", k=digits + 2, names=names,
                                tol=tr("or (±5 %)") if digits == 2 else tr("marron (±1 %)")))
                if not math.isclose(real, v):
                    lines.append(tr("  (valeur arrondie : {v})", v=ohms_text(real)))
            return "\n".join([ohms_text(v), ""] + lines)
        digits = [o["b1"], o["b2"]] + ([o["b3"]] if o["mode"] == "colors5" else [])
        sig = int("".join(str(COLORS.index(c)) for c in digits))
        v = sig * MULT[o["mult"]]
        tol = TOLERANCE[o["tol"]]
        return "\n".join([
            f"{ohms_text(v)}  ±{fmt_num(tol)} %",
            tr("Plage : {lo} à {hi}", lo=ohms_text(v * (1 - tol / 100)), hi=ohms_text(v * (1 + tol / 100))),
        ])


# --------------------------------------------------------------------------- physique

G = 9.80665  # m/s², pesanteur standard
SOUND = 343  # m/s dans l'air à 20 °C


def ohm_law(u: float, i: float, r: float) -> tuple[float, float, float]:
    """Deux grandeurs connues (la troisième à 0) → tension (V), intensité (A), résistance (Ω)."""
    known = [x != 0 for x in (u, i, r)]
    if sum(known) != 2:
        raise ToolError(tr("renseignez exactement deux valeurs sur trois (la troisième à 0)."))
    if not u:
        u = i * r
    elif not i:
        i = u / r
    else:
        r = u / i
    return u, i, r


def remaining(initial: float, half_life: float, elapsed: float) -> float:
    return initial * 0.5 ** (elapsed / half_life)


def free_fall(height: float) -> tuple[float, float]:
    """Durée (s) et vitesse d'arrivée (m/s) d'une chute libre sans frottement de l'air."""
    t = math.sqrt(2 * height / G)
    return t, G * t


@register
class Physics(GeneratorTool):
    id = "physics"
    name = "Petits calculs de physique"
    category = CAT
    description = ("Loi d'Ohm et puissance, distance d'un orage (délai entre éclair et tonnerre), chute libre, "
                   "décroissance radioactive (demi-vie).")
    keywords = "physique loi d'ohm tension intensité puissance orage éclair tonnerre chute libre demi-vie radioactivité"
    options = [
        Opt("mode", "Calcul", "choice", "ohm", [("ohm", "Loi d'Ohm"), ("storm", "Distance d'un orage"),
                                                 ("fall", "Chute libre"), ("halflife", "Demi-vie")]),
        Opt("u", "Tension", "float", 12, maximum=1e6, suffix=" V", visible_if=("mode", ("ohm",)),
            help="Laissez à 0 la valeur à calculer."),
        Opt("i", "Intensité", "float", 0, maximum=1e6, step=0.1, suffix=" A", visible_if=("mode", ("ohm",))),
        Opt("r", "Résistance", "float", 220, maximum=1e9, suffix=" Ω", visible_if=("mode", ("ohm",))),
        Opt("seconds", "Délai éclair → tonnerre", "float", 6, maximum=600, suffix=" s", visible_if=("mode", ("storm",))),
        Opt("height", "Hauteur", "float", 20, maximum=1e5, suffix=" m", visible_if=("mode", ("fall",))),
        Opt("initial", "Quantité initiale", "float", 100, maximum=1e12, visible_if=("mode", ("halflife",))),
        Opt("half", "Demi-vie", "float", 30, minimum=0.01, maximum=1e12, visible_if=("mode", ("halflife",))),
        Opt("elapsed", "Durée écoulée", "float", 60, maximum=1e12, visible_if=("mode", ("halflife",)),
            help="Dans la même unité que la demi-vie (années, jours…)."),
    ]

    def generate(self, o):
        m = o["mode"]
        if m == "ohm":
            u, i, r = ohm_law(o["u"], o["i"], o["r"])
            return "\n".join([tr("Tension : {v} V", v=n(u, 4)), tr("Intensité : {v} A ({ma} mA)", v=n(i, 6),
                                                                                  ma=n(i * 1000, 3)),
                              tr("Résistance : {v}", v=ohms_text(r)), tr("Puissance : {v} W", v=n(u * i, 4))])
        if m == "storm":
            d = o["seconds"] * SOUND
            return "\n".join([tr("L'orage est à environ {km} km ({m} m).", km=n(d / 1000, 1), m=n(d, 0)),
                              tr("Le son parcourt environ 1 km en 3 secondes. En dessous de 10 km, mettez-vous à l'abri.")])
        if m == "fall":
            t, v = free_fall(o["height"])
            return "\n".join([tr("Durée de la chute : {t} s", t=n(t, 2)),
                              tr("Vitesse à l'arrivée : {v} m/s ({kmh} km/h)", v=n(v, 1), kmh=n(v * 3.6, 0)),
                              tr("Sans frottement de l'air : la réalité est plus lente pour les longues chutes.")])
        left = remaining(o["initial"], o["half"], o["elapsed"])
        return "\n".join([tr("Quantité restante : {v} ({p} %)", v=n(left, 4),
                             p=n(left / o["initial"] * 100 if o["initial"] else 0, 2)),
                          tr("Demi-vies écoulées : {v}", v=n(o["elapsed"] / o["half"], 2))])


# --------------------------------------------------------------------------- soleil et lune

J2000 = 2451545.0
EPOCH = dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)  # jour julien 2451545,0


def _from_jd(jd: float) -> dt.datetime:
    return EPOCH + dt.timedelta(days=jd - J2000)


def sun_times(day: dt.date, lat: float, lon: float, altitude: float = -0.833):
    """Midi solaire, lever et coucher (UTC) par l'équation du lever du soleil (précision : une à deux minutes).
    altitude : -0,833° pour le lever apparent, -6° pour l'aube civile. Lever et coucher valent None quand le soleil
    ne passe pas cette altitude ce jour-là (jour ou nuit polaire) ; polar indique alors lequel."""
    rad = math.radians
    nday = day.toordinal() - dt.date(2000, 1, 1).toordinal()
    j = nday - lon / 360
    m = (357.5291 + 0.98560028 * j) % 360
    c = 1.9148 * math.sin(rad(m)) + 0.02 * math.sin(rad(2 * m)) + 0.0003 * math.sin(rad(3 * m))
    lam = (m + c + 180 + 102.9372) % 360
    transit = J2000 + j + 0.0053 * math.sin(rad(m)) - 0.0069 * math.sin(rad(2 * lam))
    decl = math.asin(math.sin(rad(lam)) * math.sin(rad(23.4397)))
    cos_w = (math.sin(rad(altitude)) - math.sin(rad(lat)) * math.sin(decl)) / (math.cos(rad(lat)) * math.cos(decl))
    if abs(cos_w) > 1:
        return _from_jd(transit), None, None, "day" if cos_w < -1 else "night"
    w = math.degrees(math.acos(cos_w)) / 360
    return _from_jd(transit), _from_jd(transit - w), _from_jd(transit + w), None


SYNODIC = 29.530588853
NEW_MOON_REF = 2451550.09766  # nouvelle lune du 6 janvier 2000, 18 h 14 UTC
PHASES = [N_("Nouvelle lune"), N_("Premier croissant"), N_("Premier quartier"), N_("Lune gibbeuse croissante"),
          N_("Pleine lune"), N_("Lune gibbeuse décroissante"), N_("Dernier quartier"), N_("Dernier croissant")]


def moon_phase(when: dt.datetime) -> tuple[float, float, str]:
    """Âge de la Lune (jours depuis la nouvelle lune), fraction éclairée (0 à 1) et nom de la phase (moyenne : à
    quelques heures près)."""
    jd = J2000 + (when - EPOCH).total_seconds() / 86400
    age = (jd - NEW_MOON_REF) % SYNODIC
    lit = (1 - math.cos(2 * math.pi * age / SYNODIC)) / 2
    quarter = age / SYNODIC * 4  # 0 nouvelle lune, 1 premier quartier, 2 pleine lune, 3 dernier quartier
    near = round(quarter)
    if abs(quarter - near) * SYNODIC / 4 <= 1:  # à un jour près : l'instant nommé (nouvelle lune, quartier…)
        return age, lit, PHASES[near % 4 * 2]
    return age, lit, PHASES[int(quarter) * 2 + 1]


@register
class SunMoon(GeneratorTool):
    id = "sun-moon"
    name = "Lever et coucher du soleil, phase de la Lune"
    category = CAT
    description = ("Heures de lever et de coucher du soleil, aube et crépuscule, durée du jour, et phase de la Lune "
                   "pour un lieu et une date. Heures données à l'heure de cet ordinateur.")
    keywords = "soleil lever coucher aube crépuscule durée du jour lune phase pleine lune nouvelle lune astronomie photo"
    options = [
        Opt("date", "Date", "str", "", placeholder="AAAA-MM-JJ (vide : aujourd'hui)"),
        Opt("lat", "Latitude", "float", 48.86, minimum=-90, maximum=90, step=0.1, suffix=" °",
            help="Nord positif. Paris : 48,86 ; Lyon : 45,76 ; Marseille : 43,30."),
        Opt("lon", "Longitude", "float", 2.35, minimum=-180, maximum=180, step=0.1, suffix=" °",
            help="Est positif. Paris : 2,35 ; Lyon : 4,84 ; Marseille : 5,37."),
    ]

    def generate(self, o):
        text = o["date"].strip()
        try:
            day = dt.date.fromisoformat(text) if text else dt.date.today()
        except ValueError:
            raise ToolError(tr("date attendue au format AAAA-MM-JJ, par exemple 2026-06-21.")) from None
        noon, rise, set_, polar = sun_times(day, o["lat"], o["lon"])

        def hm(t):
            return t.astimezone().strftime("%H:%M") if t else "—"
        lines = [day.isoformat(), "", tr("☀ Midi solaire : {t}", t=hm(noon))]
        if polar:
            lines.append(tr("Le soleil ne se couche pas ce jour-là.") if polar == "day"
                         else tr("Le soleil ne se lève pas ce jour-là."))
        else:
            length = set_ - rise
            lines += [tr("Lever : {t}    Coucher : {u}", t=hm(rise), u=hm(set_)),
                      tr("Durée du jour : {h} h {m:02d}", h=length.seconds // 3600, m=length.seconds // 60 % 60)]
            _, dawn, dusk, _ = sun_times(day, o["lat"], o["lon"], -6)
            if dawn:
                lines.append(tr("Aube civile : {t}    Crépuscule civil : {u}", t=hm(dawn), u=hm(dusk)))
        age, lit, phase = moon_phase(dt.datetime.combine(day, dt.time(12), dt.timezone.utc))
        full = day + dt.timedelta(days=round((SYNODIC / 2 - age) % SYNODIC))
        new = day + dt.timedelta(days=round((SYNODIC - age) % SYNODIC))
        lines += ["", tr("🌙 {phase}, éclairée à {p} %", phase=tr(phase), p=round(lit * 100)),
                  tr("Prochaine pleine lune : vers le {d}", d=full.isoformat()),
                  tr("Prochaine nouvelle lune : vers le {d}", d=new.isoformat())]
        return "\n".join(lines)
