"""Calculs « à la française » : impôt sur le revenu, frais kilométriques, congés payés, indemnité de licenciement,
révision de loyer, IMC et besoins caloriques, recette à ajuster.

Les barèmes changent chaque année : ils sont regroupés en tête de fichier (BAREMES) pour être mis à jour facilement.
Ce sont des estimations : les résultats rappellent leurs limites.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction

from ...core import Opt, ToolError
from .. import register
from ..texte.essentiels import GeneratorTool, TransformTool
from .essentiels import n
from ...i18n import N_, tr

CAT = "Utilitaires"

# --------------------------------------------------------------------------- barèmes

# Impôt 2026 sur les revenus 2025 (loi de finances 2026 n° 2026-103 du 19 février 2026 : barème indexé de 0,9 %).
IR = {
    "annee": "2026 (revenus 2025)",
    "tranches": [(11_600, 0.0), (29_579, 0.11), (84_577, 0.30), (181_917, 0.41), (math.inf, 0.45)],
    "plafond_demi_part": 1_807,          # avantage maximal par demi-part supplémentaire
    "plafond_parent_isole": 4_262,       # part du premier enfant d'un parent isolé (case T)
    "decote": {1: (897, 1_982), 2: (1_483, 3_277)},  # (montant, seuil d'impôt brut) seul / couple
    "abattement_10": (509, 14_555),      # déduction forfaitaire 10 % sur salaires : minimum, maximum (par personne)
    "abattement_pensions": (454, 4_439), # retraites : minimum par personne, maximum par foyer
    "seuil_recouvrement": 61,
}

# Barème kilométrique (inchangé depuis 2023, toujours applicable aux revenus 2025) : (a, b) → d × a + b
IK_VOITURE = {  # tranches : d ≤ 5 000 ; 5 001-20 000 ; > 20 000 km
    3: [(0.529, 0), (0.316, 1_065), (0.370, 0)],
    4: [(0.606, 0), (0.340, 1_330), (0.407, 0)],
    5: [(0.636, 0), (0.357, 1_395), (0.427, 0)],
    6: [(0.665, 0), (0.374, 1_457), (0.447, 0)],
    7: [(0.697, 0), (0.394, 1_515), (0.470, 0)],
}
IK_MOTO = {  # tranches : d ≤ 3 000 ; 3 001-6 000 ; > 6 000 km
    "1-2": [(0.395, 0), (0.099, 891), (0.248, 0)],
    "3-5": [(0.468, 0), (0.082, 1_158), (0.275, 0)],
    "5+": [(0.606, 0), (0.079, 1_583), (0.343, 0)],
}
IK_CYCLO = [(0.315, 0), (0.079, 711), (0.198, 0)]
IK_ELEC = 0.20  # majoration des véhicules 100 % électriques


# Année des barèmes de ce fichier et de calculs_fr_social.py : à changer à chaque mise à jour annuelle des barèmes.
BAREMES_ANNEE = 2026


def stale_note(today=None) -> str:
    """Avertissement affiché quand les barèmes ont plus d'un an : les montants légaux ont pu changer depuis."""
    import datetime

    year = (today or datetime.date.today()).year
    if year <= BAREMES_ANNEE:
        return ""
    return (f"⚠ Barèmes de {BAREMES_ANNEE} : nous sommes en {year}, des montants ont pu changer depuis. Vérifiez "
            "qu'une version plus récente d'OpenToolbox n'existe pas (Aide › Mises à jour).")


def dated(cls):
    """Outil dont le résultat dépend des barèmes datés : ajoute l'avertissement s'ils sont périmés."""
    orig = cls.generate

    def generate(self, o):
        out = orig(self, o)
        note = stale_note()
        return f"{out}\n\n{note}" if note else out

    cls.generate = generate
    return cls


def euros(x: float, dec: int = 0) -> str:
    s = f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")
    return f"{s} €"


def num(x: float, dec: int = 2) -> str:
    """Toujours à la française : pour les outils propres à la France (french_only), dont le texte n'est pas traduit.
    Ailleurs, sciences.n suit la langue de l'interface."""
    s = f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")
    if dec and "," in s:
        s = s.rstrip("0").rstrip(",")
    return s


# --------------------------------------------------------------------------- impôt sur le revenu


def tax_from_brackets(r: float, parts: float) -> float:
    q = max(r, 0) / parts
    tax, low = 0.0, 0.0
    for high, rate in IR["tranches"]:
        if q > low:
            tax += (min(q, high) - low) * rate
        low = high
    return tax * parts


def marginal_rate(r: float, parts: float) -> float:
    q = max(r, 0) / parts
    for high, rate in IR["tranches"]:
        if q <= high:
            return rate
    return IR["tranches"][-1][1]


def household_parts(situation: str, children: int, isolated: bool) -> tuple[float, float]:
    """(parts du foyer, parts « de base » sans les enfants) ; veuf avec enfant : comme un couple."""
    base = 2.0 if situation == "couple" or (situation == "veuf" and children) else 1.0
    kids = 0.5 * min(children, 2) + 1.0 * max(children - 2, 0)
    # case T (CGI 194 II) : célibataires, divorcés ou séparés seulement ; pas les veufs (BOFiP BOI-IR-LIQ-10-20-20-10)
    extra = 0.5 if isolated and situation == "single" and children else 0.0
    return base + kids + extra, (2.0 if situation == "couple" else 1.0)


def compute_income_tax(salary1: float, salary2: float, pensions: float, other: float, situation: str,
                       children: int, isolated: bool, pensions2: float = 0.0) -> dict:
    lo, hi = IR["abattement_10"]
    net_sal = 0.0
    for s in (salary1, salary2 if situation == "couple" else 0.0):
        if s > 0:
            net_sal += s - min(max(s * 0.10, lo), hi, s)
    plo, phi = IR["abattement_pensions"]
    # abattement de 10 % : minimum par pensionné, plafond pour l'ensemble du foyer (CGI art. 158-5-a)
    pens = [p for p in (pensions, pensions2 if situation == "couple" else 0.0) if p > 0]
    pen_ab = min(sum(min(max(p * 0.10, plo), p) for p in pens), phi)
    r = max(net_sal + sum(pens) - pen_ab + other, 0.0)
    parts, base_parts = household_parts(situation, children, isolated)
    gross_full = tax_from_brackets(r, parts)
    gross_base = tax_from_brackets(r, base_parts)
    # plafonnement du quotient familial : l'avantage des demi-parts supplémentaires est limité
    half = round((parts - base_parts) * 2)
    if isolated and situation == "single" and children:
        cap = IR["plafond_parent_isole"] + IR["plafond_demi_part"] * max(half - 2, 0)
    else:
        cap = IR["plafond_demi_part"] * half
    capped = gross_base - cap > gross_full
    gross = max(gross_full, gross_base - cap)
    amount, threshold = IR["decote"][2 if situation == "couple" else 1]
    decote = max(0.0, amount - 0.4525 * gross) if gross < threshold else 0.0
    decote = min(decote, gross)
    net = max(gross - decote, 0.0)
    collected = 0.0 if net < IR["seuil_recouvrement"] else net
    return {"revenu": r, "parts": parts, "brut": gross, "plafonne": capped, "decote": decote, "net": net,
            "du": collected, "tmi": marginal_rate(r, parts), "taux_moyen": collected / r if r else 0.0}


@register
@dated
class IncomeTax(GeneratorTool):
    id = "income-tax"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Simulateur d'impôt sur le revenu"
    category = CAT
    description = (f"Estime l'impôt {IR['annee']} : quotient familial et son plafonnement, décote, taux marginal et "
                   "taux moyen, à partir des salaires, retraites et autres revenus.")
    keywords = "impôt revenu irpp simulateur fiscal tranche marginale tmi quotient familial parts décote déclaration"
    options = [
        Opt("situation", "Situation", "choice", "single", [("single", "Célibataire, divorcé(e)"),
                                                           ("couple", "Marié(e) ou pacsé(e)"), ("veuf", "Veuf / veuve")]),
        Opt("children", "Enfants à charge", "int", 0, minimum=0, maximum=15),
        Opt("isolated", "Parent isolé (élève seul ses enfants, case T)", "bool", False,
            visible_if=("situation", ("single",))),
        Opt("salary1", "Salaires nets imposables (déclarant 1)", "float", 30_000, maximum=10_000_000, step=500,
            suffix=" € / an", help="Montant annuel « net imposable » de la fiche de paie de décembre, avant l'abattement de 10 %."),
        Opt("salary2", "Salaires nets imposables (déclarant 2)", "float", 0, maximum=10_000_000, step=500,
            suffix=" € / an", visible_if=("situation", ("couple",))),
        Opt("pensions", "Retraites et pensions (déclarant 1)", "float", 0, maximum=10_000_000, step=500,
            suffix=" € / an"),
        Opt("pensions2", "Retraites et pensions (déclarant 2)", "float", 0, maximum=10_000_000, step=500,
            suffix=" € / an", visible_if=("situation", ("couple",))),
        Opt("other", "Autres revenus imposables (déjà nets)", "float", 0, maximum=10_000_000, step=500, suffix=" € / an",
            help="Revenus fonciers nets, BIC/BNC après abattement, etc."),
    ]

    def generate(self, o):
        r = compute_income_tax(o["salary1"], o["salary2"], o["pensions"], o["other"], o["situation"],
                               o["children"], o["isolated"], o.get("pensions2", 0.0))
        lines = [
            f"Impôt sur le revenu {IR['annee']}",
            "",
            f"Revenu net imposable      {euros(r['revenu'])}",
            f"Nombre de parts           {num(r['parts'], 1)}",
            f"Quotient familial         {euros(r['revenu'] / r['parts'])} par part",
            f"Impôt brut                {euros(r['brut'])}" + ("  (quotient familial plafonné)" if r["plafonne"] else ""),
        ]
        if r["decote"]:
            lines.append(f"Décote                    − {euros(r['decote'])}")
        lines += [
            "",
            f"IMPÔT À PAYER             {euros(r['du'])}" + (f"  (moins de {IR['seuil_recouvrement']} € : non recouvré)"
                                                           if r["net"] and not r["du"] else ""),
            f"Soit par mois             {euros(r['du'] / 12)}",
            "",
            f"Taux marginal (TMI)       {num(r['tmi'] * 100, 0)} %",
            f"Taux moyen d'imposition   {num(r['taux_moyen'] * 100, 2)} %",
            "",
            "Estimation indicative : ne tient pas compte des réductions et crédits d'impôt (dons, emploi à domicile,",
            "garde d'enfants…), des pensions alimentaires ni de la contribution sur les hauts revenus.",
            "Simulateur officiel : impots.gouv.fr",
        ]
        return "\n".join(lines)


# --------------------------------------------------------------------------- frais kilométriques


def mileage_allowance(km: float, vehicle: str, power: str, electric: bool) -> tuple[float, str]:
    if vehicle == "voiture":
        cv = min(max(int(power), 3), 7)
        table, limits = IK_VOITURE[cv], (5_000, 20_000)
    elif vehicle == "moto":
        table, limits = IK_MOTO[power], (3_000, 6_000)
    else:
        table, limits = IK_CYCLO, (3_000, 6_000)
    i = 0 if km <= limits[0] else 1 if km <= limits[1] else 2
    a, b = table[i]
    amount = km * a + b
    formula = f"{num(km, 0)} km × {num(a, 3)}" + (f" + {num(b, 0)}" if b else "")
    if electric:
        amount *= 1 + IK_ELEC
        formula += f", majoré de {num(IK_ELEC * 100, 0)} % (électrique)"
    return amount, formula


@register
@dated
class MileageAllowance(GeneratorTool):
    id = "mileage"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Frais kilométriques (barème fiscal)"
    category = CAT
    description = ("Calcule les frais réels de trajet selon le barème kilométrique officiel (voiture, moto, "
                   "cyclomoteur, majoration électrique), à partir d'une distance annuelle ou d'un trajet quotidien.")
    keywords = "frais kilométriques barème indemnités ik frais réels trajet domicile travail voiture cv impôts"
    options = [
        Opt("vehicle", "Véhicule", "choice", "voiture", [("voiture", "Voiture"), ("moto", "Moto ou scooter (> 50 cm³)"),
                                                         ("cyclo", "Cyclomoteur (≤ 50 cm³)")]),
        Opt("cv", "Puissance fiscale", "choice", "5", [("3", "3 CV et moins"), ("4", "4 CV"), ("5", "5 CV"),
                                                        ("6", "6 CV"), ("7", "7 CV et plus")],
            visible_if=("vehicle", ("voiture",))),
        Opt("cvmoto", "Puissance fiscale", "choice", "3-5", [("1-2", "1 ou 2 CV"), ("3-5", "3 à 5 CV"), ("5+", "Plus de 5 CV")],
            visible_if=("vehicle", ("moto",))),
        Opt("electric", "Véhicule 100 % électrique (+ 20 %)", "bool", False),
        Opt("mode", "Distance", "choice", "commute", [("commute", "Trajet domicile-travail"), ("total", "Total annuel connu")]),
        Opt("oneway", "Distance aller", "float", 20, maximum=1000, step=1, suffix=" km", visible_if=("mode", ("commute",))),
        Opt("days", "Jours travaillés dans l'année", "int", 218, minimum=1, maximum=366, visible_if=("mode", ("commute",))),
        Opt("trips", "Allers-retours par jour", "int", 1, minimum=1, maximum=4, visible_if=("mode", ("commute",)),
            help="2 si vous rentrez déjeuner chez vous."),
        Opt("km", "Kilomètres parcourus dans l'année", "float", 8_000, maximum=500_000, step=100, suffix=" km",
            visible_if=("mode", ("total",))),
    ]

    def generate(self, o):
        notes = []
        if o["mode"] == "commute":
            per_trip = o["oneway"]
            if per_trip > 40:
                notes.append("Au-delà de 40 km par trajet, seuls les 40 premiers km sont retenus, sauf circonstances "
                             "particulières justifiées (vous pouvez alors utiliser « Total annuel connu »).")
                per_trip = 40.0
            km = per_trip * 2 * o["trips"] * o["days"]
            dist = (f"{num(per_trip, 1)} km × 2 × {o['trips']} aller-retour(s) × {o['days']} jours = "
                    f"{num(km, 0)} km")
        else:
            km = o["km"]
            dist = f"{num(km, 0)} km"
        power = {"voiture": o["cv"], "moto": o["cvmoto"], "cyclo": ""}[o["vehicle"]]
        amount, formula = mileage_allowance(km, o["vehicle"], power, o["electric"])
        lines = [f"Distance retenue : {dist}", f"Calcul : {formula}", "",
                 f"FRAIS DÉDUCTIBLES : {euros(amount)} par an  (≈ {euros(amount / 12)} par mois)", ""]
        lines += notes
        lines += ["Le barème couvre l'achat (dépréciation), l'entretien, les pneus, le carburant et l'assurance ;",
                  "les péages et le stationnement s'ajoutent sur justificatifs.",
                  "Les frais réels remplacent l'abattement de 10 % : ne les déclarez que s'ils sont plus élevés."]
        return "\n".join(lines)


# --------------------------------------------------------------------------- congés payés


@register
class PaidLeave(GeneratorTool):
    id = "paid-leave"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Congés payés : jours acquis et indemnité"
    category = CAT
    description = ("Jours de congés acquis (2,5 jours ouvrables par mois) et indemnité de congés : comparaison de "
                   "la règle du dixième et du maintien de salaire, la plus favorable s'applique.")
    keywords = "congés payés jours acquis indemnité dixième maintien salaire vacances ouvrables ouvrés"
    options = [
        Opt("months", "Mois travaillés sur la période de référence", "float", 12, minimum=0, maximum=12, step=0.5,
            help="La période de référence va généralement du 1er juin au 31 mai."),
        Opt("gross_total", "Salaire brut total perçu sur la période", "float", 30_000, maximum=10_000_000, step=500,
            suffix=" €", help="Primes liées au travail comprises (hors 13e mois et primes annuelles)."),
        Opt("monthly", "Salaire brut mensuel actuel", "float", 2_500, maximum=1_000_000, step=50, suffix=" €"),
        Opt("taken", "Jours de congés à calculer", "int", 10, minimum=1, maximum=60, suffix=" jours ouvrables"),
    ]

    def generate(self, o):
        acquired = min(30, math.ceil(o["months"] * 2.5))
        if acquired == 0:
            return "Aucun jour acquis sur cette période."
        taken = min(o["taken"], acquired)
        dixieme_total = o["gross_total"] * 0.10
        dixieme = dixieme_total * taken / acquired
        maintien = o["monthly"] / 26 * taken  # méthode des jours ouvrables (≈ 26 par mois)
        best = max(dixieme, maintien)
        lines = [
            f"Jours acquis : {acquired} jours ouvrables (≈ {num(acquired * 5 / 6, 1)} jours ouvrés)",
            "",
            f"Pour {taken} jour(s) de congé :",
            f"  Règle du dixième     {euros(dixieme, 2)}   (10 % de {euros(o['gross_total'])} = {euros(dixieme_total, 2)}"
            f" pour {acquired} jours)",
            f"  Maintien de salaire  {euros(maintien, 2)}   ({euros(o['monthly'])} ÷ 26 × {taken})",
            "",
            f"INDEMNITÉ DUE : {euros(best, 2)} brut  ({'dixième' if dixieme > maintien else 'maintien de salaire'}, "
            "la plus favorable)",
        ]
        if o["taken"] > acquired:
            lines.append(f"\nAttention : vous n'avez acquis que {acquired} jours.")
        lines.append("\nEstimation : la convention collective ou l'entreprise peut prévoir des règles plus favorables.")
        return "\n".join(lines)


# --------------------------------------------------------------------------- indemnité de licenciement


@register
class SeverancePay(GeneratorTool):
    id = "severance"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Indemnité de licenciement / rupture conventionnelle"
    category = CAT
    description = ("Indemnité légale minimale de licenciement ou de rupture conventionnelle : 1/4 de mois par année "
                   "d'ancienneté jusqu'à 10 ans, 1/3 au-delà, avec le salaire de référence le plus favorable.")
    keywords = "indemnité licenciement rupture conventionnelle ancienneté salaire référence légale départ"
    options = [
        Opt("years", "Ancienneté : années", "int", 5, minimum=0, maximum=60),
        Opt("months", "Ancienneté : mois en plus", "int", 0, minimum=0, maximum=11),
        Opt("avg12", "Salaire brut mensuel moyen des 12 derniers mois", "float", 2_500, maximum=1_000_000, step=50, suffix=" €"),
        Opt("avg3", "Salaire brut mensuel moyen des 3 derniers mois", "float", 2_500, maximum=1_000_000, step=50, suffix=" €",
            help="Primes annuelles ou exceptionnelles proratisées."),
    ]

    def generate(self, o):
        seniority = o["years"] + o["months"] / 12
        if seniority < 8 / 12:
            return ("Pas d'indemnité légale : il faut au moins 8 mois d'ancienneté ininterrompue.\n"
                    "(Une indemnité peut toutefois être prévue par la convention collective ou le contrat.)")
        ref = max(o["avg12"], o["avg3"])
        first = min(seniority, 10)
        rest = max(seniority - 10, 0)
        amount = ref * (first / 4 + rest / 3)
        lines = [
            f"Ancienneté retenue : {num(seniority, 2)} ans",
            f"Salaire de référence : {euros(ref, 2)}  (le plus favorable des deux moyennes)",
            "",
            f"  {num(first, 2)} an(s) × 1/4 × {euros(ref, 2)} = {euros(ref * first / 4, 2)}",
        ]
        if rest:
            lines.append(f"  {num(rest, 2)} an(s) × 1/3 × {euros(ref, 2)} = {euros(ref * rest / 3, 2)}")
        lines += [
            "",
            f"INDEMNITÉ LÉGALE MINIMALE : {euros(amount, 2)} brut",
            "",
            "C'est un minimum : la convention collective ou le contrat peut prévoir davantage, et une rupture",
            "conventionnelle peut être négociée au-dessus. Hors faute grave ou lourde.",
        ]
        return "\n".join(lines)


# --------------------------------------------------------------------------- révision de loyer


@register
@dated
class RentReview(GeneratorTool):
    id = "rent-review"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Révision de loyer (IRL)"
    category = CAT
    description = ("Calcule le loyer révisé selon l'indice de référence des loyers (IRL) publié chaque trimestre "
                   "par l'Insee : loyer × nouvel indice ÷ ancien indice.")
    keywords = "loyer révision irl indice référence loyers insee augmentation bail propriétaire locataire"
    options = [
        Opt("rent", "Loyer actuel hors charges", "float", 750, maximum=1_000_000, step=10, suffix=" €"),
        Opt("old", "IRL de référence (trimestre du bail, il y a un an)", "float", 145.47, maximum=1000, step=0.01,
            help="Indice du trimestre indiqué dans le bail, pour l'année précédente."),
        Opt("new", "Nouvel IRL (même trimestre, dernière valeur publiée)", "float", 146.60, maximum=1000, step=0.01),
    ]

    def generate(self, o):
        if o["old"] <= 0 or o["new"] <= 0:
            raise ToolError("Saisissez les deux indices IRL.")
        new_rent = o["rent"] * o["new"] / o["old"]
        delta = new_rent - o["rent"]
        return "\n".join([
            f"{euros(o['rent'], 2)} × {num(o['new'], 2)} ÷ {num(o['old'], 2)}",
            "",
            f"NOUVEAU LOYER : {euros(new_rent, 2)} par mois",
            f"Variation : {'+' if delta >= 0 else '−'}{euros(abs(delta), 2)} par mois "
            f"({'+' if delta >= 0 else '−'}{num(abs(delta) / o['rent'] * 100 if o['rent'] else 0, 2)} %), "
            f"soit {euros(abs(delta) * 12, 2)} par an",
            "",
            "Valeurs de l'IRL : insee.fr (rechercher « indice de référence des loyers »).",
            "La révision n'est possible qu'une fois par an, si le bail le prévoit ; le bailleur a un an pour la demander.",
            "Les logements classés F ou G (DPE) ne peuvent plus être augmentés.",
        ])


# --------------------------------------------------------------------------- santé


BMI_CLASSES = [(16.5, N_("dénutrition")), (18.5, N_("maigreur")), (25, N_("corpulence normale")), (30, N_("surpoids")),
               (35, N_("obésité modérée")), (40, N_("obésité sévère")), (math.inf, N_("obésité morbide"))]
ACTIVITY = [(1.2, "Sédentaire (peu ou pas de sport)"), (1.375, "Légère (1 à 3 séances par semaine)"),
            (1.55, "Modérée (3 à 5 séances par semaine)"), (1.725, "Intense (6 à 7 séances par semaine)"),
            (1.9, "Très intense (travail physique + sport)")]


@register
class BodyCalc(GeneratorTool):
    id = "bmi"
    name = "IMC et besoins caloriques"
    category = CAT
    description = "Indice de masse corporelle, fourchette de poids de référence, métabolisme de base et besoins caloriques journaliers."
    keywords = "imc bmi poids taille calories métabolisme besoins énergétiques régime santé kcal"
    options = [
        Opt("weight", "Poids", "float", 70, minimum=20, maximum=400, step=0.5, suffix=" kg"),
        Opt("height", "Taille", "int", 175, minimum=100, maximum=250, suffix=" cm"),
        Opt("age", "Âge", "int", 35, minimum=15, maximum=110, suffix=" ans"),
        Opt("sex", "Sexe", "choice", "f", [("f", "Femme"), ("m", "Homme")]),
        Opt("activity", "Activité physique", "choice", 1.375, ACTIVITY),
    ]

    def generate(self, o):
        h = o["height"] / 100
        bmi = o["weight"] / (h * h)
        label = next(lab for lim, lab in BMI_CLASSES if bmi < lim)
        bmr = 10 * o["weight"] + 6.25 * o["height"] - 5 * o["age"] + (5 if o["sex"] == "m" else -161)
        tdee = bmr * o["activity"]
        return "\n".join([
            tr("IMC : {bmi}  ({label})", bmi=n(bmi, 1), label=tr(label)),
            tr("Poids de référence pour {cm} cm : {lo} à {hi} kg", cm=o["height"], lo=n(18.5 * h * h, 1),
               hi=n(24.9 * h * h, 1)),
            "",
            tr("Métabolisme de base : {v} kcal / jour  (formule de Mifflin-St Jeor)", v=n(bmr, 0)),
            tr("Besoins journaliers : {v} kcal", v=n(tdee, 0)),
            tr("  pour perdre ≈ {kg} kg / semaine : {v} kcal", kg=n(0.5, 1),
               v=n(max(tdee - 500, 1200 if o["sex"] == "f" else 1500), 0)),
            tr("  pour prendre ≈ {kg} kg / semaine : {v} kcal", kg=n(0.25, 2), v=n(tdee + 250, 0)),
            "",
            tr("Repères généraux pour un adulte, sans valeur de diagnostic. L'IMC ne distingue pas muscle et graisse ;"),
            tr("il ne s'applique pas tel quel aux enfants, aux femmes enceintes ni aux sportifs. Parlez-en à un médecin."),
        ])


# --------------------------------------------------------------------------- recette


UNICODE_FRACTIONS = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅕": "1/5", "⅛": "1/8"}
QTY = re.compile(r"(?<![\w,.])(\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?)(?![\d/])")


def parse_qty(s: str) -> Fraction:
    s = s.replace(",", ".").strip()
    if " " in s:
        whole, frac = s.split()
        return Fraction(int(whole)) + Fraction(frac)
    return Fraction(s)


def fmt_qty(q: Fraction) -> str:
    nice = {Fraction(1, 4): "1/4", Fraction(1, 3): "1/3", Fraction(1, 2): "1/2", Fraction(2, 3): "2/3",
            Fraction(3, 4): "3/4"}
    whole, rest = divmod(q, 1)
    for f, txt in nice.items():
        if abs(rest - f) < Fraction(1, 50) and q < 10:
            return f"{whole} {txt}" if whole else txt
    x = float(q)
    if x >= 100:
        return str(int(round(x / 5) * 5))  # grammes, millilitres : arrondi à 5
    if x >= 10:
        return str(round(x))
    return n(x, 1)  # suit la langue de l'interface (outil traduit)


@register
class RecipeScaler(TransformTool):
    id = "recipe"
    name = "Recette : ajuster les quantités"
    category = CAT
    description = "Recalcule les quantités d'une liste d'ingrédients pour un autre nombre de personnes (fractions comprises)."
    keywords = "recette cuisine ingrédients portions personnes quantités proportions doubler"
    input_label = "Ingrédients (un par ligne)"
    placeholder = "250 g de farine\n3 œufs\n1/2 litre de lait\n1 pincée de sel\n\nCuisson : 25 min à 180 °C"
    monospace = False
    options = [
        Opt("from_", "Recette prévue pour", "int", 4, minimum=1, maximum=500, suffix=" personnes"),
        Opt("to", "Je cuisine pour", "int", 6, minimum=1, maximum=5000, suffix=" personnes"),
    ]

    def transform(self, text, o):
        k = Fraction(o["to"], o["from_"])
        out = []
        for line in text.splitlines():
            for u, ascii_ in UNICODE_FRACTIONS.items():
                line = line.replace(u, ascii_)
            # seule la première quantité de la ligne est ajustée (« 3 œufs de 60 g » → 4,5 œufs de 60 g),
            # et pas les durées ni les températures
            if re.search(r"°|\bmin\b|\bminutes?\b|\bheures?\b|\bthermostat\b|\bth\.?\s*\d", line, re.I):
                out.append(line)
                continue
            m = QTY.search(line)
            if m:
                try:
                    q = parse_qty(m.group(1)) * k
                    line = line[:m.start()] + fmt_qty(q) + line[m.end():]
                except (ValueError, ZeroDivisionError):
                    pass
            out.append(line)
        return "\n".join(out)
