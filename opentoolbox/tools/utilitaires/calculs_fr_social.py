"""Calculs « à la française » (v1.6) : allocation chômage, retraite, prime d'activité, coût d'un salarié,
micro-entreprise ou SASU, plus-value immobilière, frais de notaire, partage de dépenses, coût d'un trajet.

Barèmes regroupés en tête de fichier, avec leur date et leur source, pour la mise à jour annuelle.
Ce sont des estimations : chaque résultat rappelle ses limites et le simulateur officiel.
"""
from __future__ import annotations

import math
import re

from ...core import Opt, ToolError
from .. import register
from ..texte.essentiels import GeneratorTool, TransformTool
from .calculs_fr import compute_income_tax, dated, euros, num
from ...i18n import tr

CAT = "Utilitaires"

# --------------------------------------------------------------------------- barèmes (vérifiés en décembre 2026)

SMIC_HORAIRE = 12.31            # brut, depuis le 1er juin 2026 (arrêté du 22 mai 2026)
SMIC_MENSUEL = 1_867.02         # brut, 35 h
PASS = 48_060                   # plafond annuel de la Sécurité sociale 2026

# Assurance chômage : montants du 1er juillet 2025, non revalorisés au 1er juillet 2026 (Unédic, 30 juin 2026)
ARE = {"fixe": 13.18, "minimum": 32.13, "seuil_degressivite": 92.57, "coef_duree": 0.75,
       "duree_max": {"moins de 55 ans": 548, "55-56 ans": 685, "57 ans et plus": 822}, "duree_min": 182}

# Prime d'activité au 1er avril 2026 (décret 2026-222 ; barème CAF)
PPA = {"forfait": 638.28, "taux_revenus": 0.5985, "bonif_max": 240.63, "bonif_debut": 709.18,
       "bonif_plein": 1_658.76, "logement": {1: 76.59, 2: 153.19, 3: 189.57}, "minimum_verse": 15}

# Retraite : point Agirc-Arrco au 1er novembre 2026 ; durée et âge après la suspension de la réforme de 2023
# (LFSS 2026). Les générations 1965 et suivantes restent à confirmer par décret.
AGIRC_POINT = 1.4587
TRIMESTRES = {1957: 166, 1958: 167, 1959: 167, 1960: 167, 1961: 168, 1962: 169, 1963: 170, 1964: 170, 1965: 171}
TRIMESTRES_APRES = 172
AGE_LEGAL = {1960: (62, 0), 1961: (62, 3), 1962: (62, 6), 1963: (62, 9), 1964: (62, 9), 1965: (63, 0),
             1966: (63, 3), 1967: (63, 6), 1968: (63, 9)}
AGE_LEGAL_APRES = (64, 0)

# Micro-entreprise 2026 (cotisations sur le chiffre d'affaires ; abattements fiscaux ; plafonds)
MICRO = {"vente": {"taux": 0.123, "abattement": 0.71, "vl": 0.010, "plafond": 203_100, "label": "Vente de marchandises"},
         "bic": {"taux": 0.212, "abattement": 0.50, "vl": 0.017, "plafond": 83_600, "label": "Prestations de services (BIC)"},
         "bnc": {"taux": 0.256, "abattement": 0.34, "vl": 0.022, "plafond": 83_600, "label": "Profession libérale (BNC)"}}
PFU = 0.314                     # prélèvement forfaitaire unique 2026 (12,8 % + 18,6 % de prélèvements sociaux)
IS = [(42_500, 0.15), (math.inf, 0.25)]

# Immobilier
PV_IR, PV_PS = 0.19, 0.172      # les plus-values immobilières restent à 17,2 % de prélèvements sociaux en 2026
EMOLUMENTS = [(6_500, 0.03870), (17_000, 0.01596), (60_000, 0.01064), (math.inf, 0.00799)]  # hors TVA


def _hm(y: int, m: int) -> str:
    return f"{y} ans" + (f" et {m} mois" if m else "")


# --------------------------------------------------------------------------- allocation chômage


@register
@dated
class Unemployment(GeneratorTool):
    id = "unemployment"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Simulateur d'allocation chômage (ARE)"
    category = CAT
    description = ("Estime l'allocation chômage journalière et mensuelle, sa durée et la dégressivité, à partir de "
                   "votre salaire et de vos mois travaillés.")
    keywords = "chômage are allocation france travail pôle emploi indemnités sjr durée dégressivité licenciement"
    options = [
        Opt("salary", "Salaire brut mensuel moyen", "float", 2_500, minimum=0, maximum=100_000, step=100, suffix=" €",
            help="Moyenne des 12 derniers mois, primes comprises."),
        Opt("months", "Mois travaillés (24 derniers mois)", "int", 24, minimum=1, maximum=36,
            help="Période regardée : 24 mois, 36 mois à partir de 55 ans."),
        Opt("age", "Âge à la fin du contrat", "choice", "moins de 55 ans",
            [(k, k) for k in ARE["duree_max"]]),
    ]

    def generate(self, o):
        if o["months"] < 6:
            return "Il faut avoir travaillé au moins 6 mois (130 jours) sur la période pour ouvrir des droits."
        sjr = o["salary"] * 12 / 365
        aj = max(0.404 * sjr + ARE["fixe"], 0.57 * sjr)
        aj = min(max(aj, ARE["minimum"]), 0.75 * sjr)
        days = math.ceil(o["months"] * 30.42 * ARE["coef_duree"] - 0.5)
        days = min(max(days, ARE["duree_min"]), ARE["duree_max"][o["age"]])
        net = aj - 0.03 * sjr if aj - 0.03 * sjr > ARE["minimum"] else aj  # retraite complémentaire
        csg = net * 0.067 if net > 61 else 0.0  # CSG-CRDS, sauf pour les petites allocations
        net -= csg
        lines = [
            "Allocation d'aide au retour à l'emploi (estimation)",
            "",
            f"Salaire journalier de référence   {euros(sjr, 2)}",
            f"Allocation brute par jour         {euros(aj, 2)}",
            f"Allocation brute par mois (30 j)  {euros(aj * 30)}",
            f"Allocation nette par mois ≈       {euros(net * 30)}",
            f"Durée d'indemnisation             {days} jours (≈ {num(days / 30.42, 1)} mois)",
        ]
        if aj > ARE["seuil_degressivite"] and o["age"] == "moins de 55 ans":
            red = max(aj * 0.7, ARE["seuil_degressivite"])
            lines += ["", f"Dégressivité : après 6 mois, l'allocation brute baisse à {euros(red, 2)} par jour "
                          f"({euros(red * 30)} par mois)."]
        lines += ["", "Estimation : le calcul officiel tient compte des jours exacts travaillés et non travaillés, des "
                      "primes et des périodes particulières (maladie, temps partiel…).",
                  "Simulateur officiel : francetravail.fr"]
        return "\n".join(lines)


# --------------------------------------------------------------------------- retraite


def generation_params(year: int) -> tuple[int, tuple[int, int]]:
    tr = TRIMESTRES.get(year, TRIMESTRES_APRES if year > 1965 else 166)
    age = AGE_LEGAL.get(year, AGE_LEGAL_APRES if year > 1968 else (62, 0))
    return tr, age


@register
@dated
class Retirement(GeneratorTool):
    id = "retirement"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Estimer sa retraite"
    category = CAT
    description = ("Estime la pension du régime général et de l'Agirc-Arrco selon l'âge de départ : âge légal, "
                   "trimestres requis, décote ou surcote, points de complémentaire.")
    keywords = "retraite pension âge légal trimestres décote surcote taux plein agirc arrco points carsat calcul départ"
    options = [
        Opt("born", "Année de naissance", "int", 1975, minimum=1950, maximum=2010),
        Opt("age", "Âge de départ envisagé", "float", 64, minimum=60, maximum=70, step=0.25, suffix=" ans",
            help="Par pas de trimestre : 64,25 = 64 ans et 3 mois."),
        Opt("quarters", "Trimestres validés au départ", "int", 172, minimum=0, maximum=250,
            help="Voir votre relevé de carrière sur info-retraite.fr."),
        Opt("sam", "Salaire annuel moyen (25 meilleures années)", "float", 30_000, minimum=0, maximum=1_000_000,
            step=1_000, suffix=" € brut", help=f"Chaque année est prise dans la limite du plafond ({PASS:,} € en 2026).".replace(",", " ")),
        Opt("points", "Points Agirc-Arrco acquis au départ", "float", 6_000, minimum=0, maximum=200_000, step=100),
        Opt("kids", "Trois enfants ou plus (élevés)", "bool", False),
    ]

    def generate(self, o):
        req, (ly, lm) = generation_params(o["born"])
        legal = ly + lm / 12
        age = o["age"]
        if age + 1e-9 < legal:
            return (f"Âge légal pour la génération {o['born']} : {_hm(ly, lm)}. Un départ plus tôt n'est possible "
                    "qu'au titre d'une carrière longue, d'un handicap ou d'une incapacité (non simulé ici).")
        q = o["quarters"]
        to_67 = max(0, round((67 - age) * 4))
        missing = max(0, min(req - q, to_67, 20))
        extra = max(0, min(q - req, round((age - legal) * 4))) if q > req else 0
        rate = 0.5 * (1 - 0.0125 * missing) if missing else 0.5
        surcote = 0.0125 * extra
        base = min(o["sam"], PASS) * rate * min(1.0, q / req) * (1 + surcote)
        comp = o["points"] * AGIRC_POINT
        if missing:
            comp *= max(0.78, 1 - 0.0125 * missing)  # coefficient de minoration approché
        if o["kids"]:
            base *= 1.10
            comp *= 1.10
        total = base + comp
        lines = [
            f"Génération {o['born']} : âge légal {_hm(ly, lm)}, {req} trimestres pour le taux plein "
            "(taux plein automatique à 67 ans)",
            "",
            f"Départ à {num(age, 2)} ans avec {q} trimestres :",
            "  " + (f"décote de {missing} trimestre(s) : taux {num(rate * 100, 3)} %" if missing else
                     "taux plein (50 %)" + (f", surcote de {extra} trimestre(s) (+{num(surcote * 100, 2)} %)"
                                             if extra else "")),
            "",
            f"Retraite de base (régime général)   {euros(base / 12)} brut / mois",
            f"Complémentaire Agirc-Arrco          {euros(comp / 12)} brut / mois",
            f"TOTAL                               {euros(total / 12)} brut / mois",
            f"Soit environ                        {euros(total / 12 * 0.905)} net / mois",
            "",
            f"Point Agirc-Arrco : {num(AGIRC_POINT, 4)} € (depuis le 1er novembre 2026).",
            "Estimation : ne tient pas compte des autres régimes (fonction publique, indépendants, MSA), du minimum "
            "contributif ni de la revalorisation future des salaires et des points. Âges et durées : réforme de 2023 "
            "suspendue pour les générations 1964-1965, valeurs suivantes à confirmer.",
            "Simulateur officiel : info-retraite.fr (M@rel)",
        ]
        return "\n".join(lines)


# --------------------------------------------------------------------------- prime d'activité


def activity_bonus(single: bool, kids: int, income1: float, income2: float, other: float, housing: bool,
                   isolated: bool) -> dict:
    """Montant mensuel de la prime d'activité (barème avril 2026)."""
    if single:
        coef = 1.0 + sum((0.5 if i == 0 else 0.3 if i == 1 else 0.4) for i in range(kids))
    else:
        coef = 1.5 + sum((0.3 if i < 2 else 0.4) for i in range(kids))
    forfait = PPA["forfait"] * coef
    if single and isolated and kids:
        forfait = PPA["forfait"] * (1.28412 + 0.42804 * kids)  # majoration pour isolement (barème CAF)
    persons = (1 if single else 2) + kids
    logement = PPA["logement"][min(persons, 3)] if housing else 0.0

    def bonif(r: float) -> float:
        if r <= PPA["bonif_debut"]:
            return 0.0
        return PPA["bonif_max"] * min(1.0, (r - PPA["bonif_debut"]) / (PPA["bonif_plein"] - PPA["bonif_debut"]))

    pro = income1 + (0 if single else income2)
    b = bonif(income1) + (0 if single else bonif(income2))
    resources = max(pro + other + logement, forfait)
    amount = forfait + PPA["taux_revenus"] * pro + b - resources
    return {"forfait": forfait, "bonif": b, "logement": logement, "amount": amount if amount >= PPA["minimum_verse"]
            else 0.0, "raw": amount}


@register
@dated
class ActivityBonus(GeneratorTool):
    id = "activity-bonus"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Simulateur de prime d'activité"
    category = CAT
    description = ("Estime la prime d'activité versée par la CAF (barème d'avril 2026) selon vos revenus du travail, "
                   "votre foyer et vos autres ressources.")
    keywords = "prime d'activité caf msa simulateur revenus modestes bonification smic complément aide"
    options = [
        Opt("situation", "Situation", "choice", "single", [("single", "Seul(e)"), ("couple", "En couple")]),
        Opt("kids", "Enfants à charge", "int", 0, minimum=0, maximum=10),
        Opt("isolated", "Parent isolé (majoration)", "bool", False, visible_if=("situation", ("single",))),
        Opt("income1", "Revenus du travail nets (vous)", "float", 1_400, minimum=0, maximum=20_000, step=50,
            suffix=" € / mois"),
        Opt("income2", "Revenus du travail nets (conjoint)", "float", 0, minimum=0, maximum=20_000, step=50,
            suffix=" € / mois", visible_if=("situation", ("couple",))),
        Opt("other", "Autres ressources du foyer", "float", 0, minimum=0, maximum=20_000, step=50, suffix=" € / mois",
            help="Allocations chômage, pensions, prestations familiales (hors aide au logement)…"),
        Opt("housing", "Aide au logement, propriétaire ou logé gratuitement", "bool", True,
            help="Un forfait logement est alors compté dans les ressources."),
    ]

    def generate(self, o):
        single = o["situation"] == "single"
        r = activity_bonus(single, o["kids"], o["income1"], o["income2"], o["other"], o["housing"],
                           single and o["isolated"])
        lines = ["Prime d'activité (estimation, barème au 1er avril 2026)", "",
                 f"Montant forfaitaire du foyer       {euros(r['forfait'], 2)}",
                 f"Bonification(s) individuelle(s)    {euros(r['bonif'], 2)}"]
        if r["logement"]:
            lines.append(f"Forfait logement déduit            {euros(r['logement'], 2)}")
        lines += ["", f"PRIME D'ACTIVITÉ ≈                 {euros(r['amount'])} par mois"]
        if 0 < r["raw"] < PPA["minimum_verse"]:
            lines.append(f"(droit inférieur à {PPA['minimum_verse']} € : non versé)")
        lines += ["", "Calcul sur la moyenne des revenus des 3 derniers mois. Les étudiants et apprentis doivent gagner "
                      "au moins 78 % du SMIC net. Simulateur officiel : caf.fr"]
        return "\n".join(lines)


# --------------------------------------------------------------------------- coût d'un salarié

EMPLOYER_RATE = 0.45     # cotisations patronales moyennes avant réduction (secteur privé, approximation)
EMPLOYEE_RATE = {"non-cadre": 0.22, "cadre": 0.25}
RGDU = {"tmin": 0.02, "tdelta": 0.3781, "exp": 1.75}  # réduction générale dégressive unique (2026), < 50 salariés


@register
@dated
class EmployeeCost(GeneratorTool):
    id = "employee-cost"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Coût d'un salarié et salaire net"
    category = CAT
    description = ("Pour un salaire brut, estime le salaire net, les cotisations patronales (réduction générale "
                   "2026 comprise) et le coût total pour l'employeur.")
    keywords = "coût salarié embauche charges patronales brut net super brut employeur réduction fillon rgdu salaire"
    options = [
        Opt("gross", "Salaire brut mensuel", "float", 2_500, minimum=0, maximum=100_000, step=50, suffix=" €"),
        Opt("status", "Statut", "choice", "non-cadre", [("non-cadre", "Non-cadre"), ("cadre", "Cadre")]),
        Opt("months", "Nombre de mois payés par an", "float", 12, minimum=12, maximum=14, step=0.5),
    ]

    def generate(self, o):
        g = o["gross"]
        annual = g * o["months"]
        smic_annual = SMIC_MENSUEL * 12
        employer = g * EMPLOYER_RATE
        red = 0.0
        if 0 < annual < 3 * smic_annual:
            c = RGDU["tmin"] + RGDU["tdelta"] * (0.5 * (3 * smic_annual / annual - 1)) ** RGDU["exp"]
            red = min(c, RGDU["tmin"] + RGDU["tdelta"]) * g
        employer = max(employer - red, 0)
        net = g * (1 - EMPLOYEE_RATE[o["status"]])
        cost = g + employer
        return "\n".join([
            f"Salaire brut                 {euros(g)} / mois",
            f"Salaire net (avant impôt) ≈  {euros(net)} / mois",
            f"Cotisations patronales ≈     {euros(employer)}" + (f"  (dont réduction générale −{euros(red)})"
                                                                 if red else ""),
            f"COÛT EMPLOYEUR ≈             {euros(cost)} / mois, {euros(cost * o['months'])} / an",
            "",
            f"Pour 100 € versés au salarié, l'employeur dépense ≈ {euros(cost / max(net, 1) * 100)}.",
            "",
            "Estimation à taux moyens : les taux exacts dépendent de la convention collective, de l'effectif, de la "
            "mutuelle et de la prévoyance. Simulateur officiel : mon-entreprise.urssaf.fr",
        ])


# --------------------------------------------------------------------------- micro-entreprise ou SASU


def corporate_tax(profit: float) -> float:
    tax, low = 0.0, 0.0
    for high, rate in IS:
        if profit > low:
            tax += (min(profit, high) - low) * rate
        low = high
    return tax


@register
@dated
class MicroVsSasu(GeneratorTool):
    id = "micro-vs-sasu"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Micro-entreprise ou SASU ?"
    category = CAT
    description = ("Compare ce qui vous reste en poche en micro-entreprise et en SASU (salaire ou dividendes) pour un "
                   "même chiffre d'affaires, après cotisations et impôts.")
    keywords = "micro-entreprise auto-entrepreneur sasu eurl statut comparer dividendes salaire président freelance"
    options = [
        Opt("ca", "Chiffre d'affaires annuel", "float", 60_000, minimum=0, maximum=5_000_000, step=1_000, suffix=" €"),
        Opt("kind", "Activité", "choice", "bnc", [(k, v["label"]) for k, v in MICRO.items()]),
        Opt("costs", "Frais réels annuels (matériel, logiciels…)", "float", 3_000, minimum=0, maximum=5_000_000,
            step=500, suffix=" €"),
        Opt("parts", "Parts fiscales du foyer", "float", 1, minimum=1, maximum=10, step=0.5),
        Opt("vl", "Micro : versement libératoire de l'impôt", "bool", False),
        Opt("salary_share", "SASU : part versée en salaire", "int", 50, minimum=0, maximum=100, suffix=" %",
            help="Le reste du bénéfice est distribué en dividendes."),
    ]

    def generate(self, o):
        m = MICRO[o["kind"]]
        ca, costs = o["ca"], o["costs"]
        parts = o["parts"]

        def ir(taxable: float) -> float:
            situation = "couple" if parts >= 2 else "single"
            kids = int(round((parts - (2 if parts >= 2 else 1)) * 2))
            r = compute_income_tax(0, 0, 0, taxable, situation, max(kids, 0), False)
            return r["du"]

        cot = ca * m["taux"]
        tax = ca * m["vl"] if o["vl"] else ir(ca * (1 - m["abattement"]))
        micro = ca - cot - costs - tax
        # SASU : le salaire du président coûte ≈ brut × 1,42 et rapporte ≈ brut × 0,78 (pas d'assurance chômage)
        profit0 = max(ca - costs, 0)
        budget = profit0 * o["salary_share"] / 100
        gross = budget / 1.42
        net_sal = gross * 0.78
        profit = profit0 - budget
        is_ = corporate_tax(profit)
        div = profit - is_
        pfu = div * PFU
        sasu_tax = ir(net_sal * 0.9) if net_sal else 0.0
        sasu = net_sal - sasu_tax + div - pfu
        lines = [f"Chiffre d'affaires {euros(ca)} — {m['label']}", ""]
        lines += ["MICRO-ENTREPRISE",
                  f"  Cotisations ({num(m['taux'] * 100, 1)} % du CA)   {euros(cot)}",
                  f"  Impôt sur le revenu{' (libératoire)' if o['vl'] else ''}      {euros(tax)}",
                  f"  Frais réels                    {euros(costs)}",
                  f"  RESTE EN POCHE                 {euros(micro)}  ({euros(micro / 12)} / mois)"]
        if ca > m["plafond"]:
            lines.append(f"  ⚠ au-delà du plafond de la micro-entreprise ({euros(m['plafond'])})")
        lines += ["", f"SASU ({o['salary_share']} % en salaire, le reste en dividendes)",
                  f"  Salaire net du président       {euros(net_sal)}  (coût pour la société {euros(budget)})",
                  f"  Impôt sur les sociétés         {euros(is_)}",
                  f"  Dividendes nets de PFU ({num(PFU * 100, 1)} %)  {euros(div - pfu)}",
                  f"  Impôt sur le revenu (salaire)  {euros(sasu_tax)}",
                  f"  RESTE EN POCHE                 {euros(sasu)}  ({euros(sasu / 12)} / mois)",
                  "", f"→ {'La micro-entreprise' if micro >= sasu else 'La SASU'} laisse ≈ {euros(abs(micro - sasu))} "
                      "de plus par an.",
                  "", "À savoir : en SASU, sans salaire, pas de droits à la retraite ni aux indemnités journalières ; "
                      "comptez aussi ≈ 1 500 à 3 000 € par an d'expert-comptable (non déduits ici). Estimation : un "
                      "expert-comptable affinera selon votre situation."]
        return "\n".join(lines)


# --------------------------------------------------------------------------- plus-value immobilière


def pv_abatements(years: int) -> tuple[float, float]:
    """Abattements pour durée de détention (impôt, prélèvements sociaux), en fraction."""
    ir = sum(0.06 for y in range(6, min(years, 21) + 1)) + (0.04 if years >= 22 else 0)
    ps = sum(0.0165 for y in range(6, min(years, 21) + 1)) + (0.016 if years >= 22 else 0) + \
        sum(0.09 for y in range(23, min(years, 30) + 1))
    return min(ir, 1.0), min(ps, 1.0)


def pv_surtax(base: float) -> float:
    """Taxe sur les plus-values immobilières élevées (> 50 000 €), avec lissage aux entrées de tranche."""
    if base <= 50_000:
        return 0.0
    steps = [(60_000, 0.02, 1 / 20), (100_000, 0.02, 0), (110_000, 0.03, 1 / 10), (150_000, 0.03, 0),
             (160_000, 0.04, 15 / 100), (200_000, 0.04, 0), (210_000, 0.05, 20 / 100), (250_000, 0.05, 0),
             (260_000, 0.06, 25 / 100)]
    for high, rate, smooth in steps:
        if base <= high:
            return base * rate - (high - base) * smooth if smooth else base * rate
    return base * 0.06


@register
@dated
class PropertyCapitalGain(GeneratorTool):
    id = "property-capital-gain"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Plus-value immobilière"
    category = CAT
    description = ("Calcule l'impôt sur la plus-value à la vente d'un bien immobilier (hors résidence principale) : "
                   "abattements selon la durée de détention, forfaits de frais et de travaux, surtaxe.")
    keywords = "plus-value immobilière vente impôt abattement durée détention résidence secondaire investissement locatif"
    options = [
        Opt("sale", "Prix de vente", "float", 300_000, minimum=0, maximum=100_000_000, step=1_000, suffix=" €"),
        Opt("buy", "Prix d'achat", "float", 200_000, minimum=0, maximum=100_000_000, step=1_000, suffix=" €"),
        Opt("years", "Années de détention (révolues)", "int", 10, minimum=0, maximum=60),
        Opt("fees", "Frais d'achat", "choice", "forfait", [("forfait", "Forfait de 7,5 % du prix d'achat"),
                                                           ("reel", "Montant réel")]),
        Opt("fees_real", "Frais d'achat réels", "float", 0, minimum=0, maximum=10_000_000, step=500, suffix=" €",
            visible_if=("fees", ("reel",))),
        Opt("works", "Travaux", "choice", "forfait", [("forfait", "Forfait de 15 % (après 5 ans de détention)"),
                                                      ("reel", "Montant réel (factures)"), ("none", "Aucun")]),
        Opt("works_real", "Travaux réels", "float", 0, minimum=0, maximum=10_000_000, step=500, suffix=" €",
            visible_if=("works", ("reel",))),
        Opt("main", "C'est ma résidence principale", "bool", False),
    ]

    def generate(self, o):
        if o["main"]:
            return "La vente de la résidence principale est exonérée d'impôt sur la plus-value."
        fees = o["buy"] * 0.075 if o["fees"] == "forfait" else o["fees_real"]
        works = (o["buy"] * 0.15 if o["works"] == "forfait" and o["years"] > 5 else
                 o["works_real"] if o["works"] == "reel" else 0.0)
        gain = o["sale"] - o["buy"] - fees - works
        if gain <= 0:
            return f"Pas de plus-value imposable (moins-value de {euros(-gain)})."
        a_ir, a_ps = pv_abatements(o["years"])
        base_ir, base_ps = gain * (1 - a_ir), gain * (1 - a_ps)
        ir, ps = base_ir * PV_IR, base_ps * PV_PS
        sur = pv_surtax(base_ir)
        total = ir + ps + sur
        lines = [f"Plus-value brute                 {euros(gain)}"
                 + (f"  (frais {euros(fees)}, travaux {euros(works)} déduits)" if fees or works else ""),
                 "",
                 f"Abattement impôt ({o['years']} ans)        {num(a_ir * 100, 1)} % → base {euros(base_ir)}",
                 f"Abattement prélèvements sociaux  {num(a_ps * 100, 2)} % → base {euros(base_ps)}",
                 "",
                 f"Impôt sur le revenu (19 %)       {euros(ir)}",
                 f"Prélèvements sociaux (17,2 %)    {euros(ps)}"]
        if sur:
            lines.append(f"Surtaxe (plus-value > 50 000 €)  {euros(sur)}")
        lines += [f"TOTAL À PAYER                    {euros(total)}",
                  f"Vous gardez                      {euros(o['sale'] - total)} sur le prix de vente",
                  "", "Exonération totale après 22 ans pour l'impôt et 30 ans pour les prélèvements sociaux. "
                      "Le notaire calcule et prélève l'impôt lors de la vente."]
        return "\n".join(lines)


# --------------------------------------------------------------------------- frais de notaire


def notary_fees(price: float, new: bool, dept_rate: float) -> dict:
    if new:
        taxes = price * 0.00715
    else:
        taxes = price * dept_rate + price * 0.012 + price * dept_rate * 0.0237
    em, low = 0.0, 0.0
    for high, rate in EMOLUMENTS:
        if price > low:
            em += (min(price, high) - low) * rate
        low = high
    em_ttc = em * 1.2
    csi = max(price * 0.001, 15)
    debours = 1_200.0
    total = taxes + em_ttc + csi + debours
    return {"taxes": taxes, "emoluments": em_ttc, "csi": csi, "debours": debours, "total": total}


@register
@dated
class NotaryFees(GeneratorTool):
    id = "notary-fees"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Frais de notaire"
    category = CAT
    description = ("Estime les « frais de notaire » d'un achat immobilier, ancien ou neuf : droits de mutation selon "
                   "le département, émoluments du notaire, contribution de sécurité immobilière, débours.")
    keywords = "frais de notaire achat immobilier droits de mutation dmto ancien neuf émoluments acquisition maison"
    options = [
        Opt("price", "Prix d'achat (hors mobilier)", "float", 250_000, minimum=1_000, maximum=100_000_000, step=1_000,
            suffix=" €"),
        Opt("kind", "Logement", "choice", "old", [("old", "Ancien"), ("new", "Neuf (moins de 5 ans, vendu en TVA)")]),
        Opt("rate", "Taux départemental", "choice", 0.05, [(0.05, "5 % (la plupart des départements en 2026)"),
                                                            (0.045, "4,5 % (taux non relevé, ou primo-accédant "
                                                                    "dans certains départements)"),
                                                            (0.038, "3,8 % (taux réduit : Indre, Morbihan, Mayotte)")],
            visible_if=("kind", ("old",))),
    ]

    def generate(self, o):
        r = notary_fees(o["price"], o["kind"] == "new", o["rate"])
        p = o["price"]
        return "\n".join([
            f"Prix {euros(p)} — logement {'neuf' if o['kind'] == 'new' else 'ancien'}",
            "",
            f"Droits et taxes (État, département, commune)  {euros(r['taxes'])}",
            f"Émoluments du notaire (TTC)                   {euros(r['emoluments'])}",
            f"Contribution de sécurité immobilière          {euros(r['csi'])}",
            f"Débours et formalités (estimation)            {euros(r['debours'])}",
            "",
            f"TOTAL ≈ {euros(r['total'])}, soit {num(r['total'] / p * 100, 2)} % du prix",
            f"Budget total de l'achat ≈ {euros(p + r['total'])}",
            "",
            "Le mobilier vendu avec le bien (cuisine équipée…) peut être déduit du prix taxé. Taux de votre "
            "département : barème DGFiP sur impots.gouv.fr ou auprès du notaire.",
        ])


# --------------------------------------------------------------------------- partage de dépenses

LINE = re.compile(r"^\s*(?P<who>[^:\d][^:]*?)\s*:?\s+(?P<amount>\d+(?:[.,]\d{1,2})?)\s*€?\s*(?P<rest>.*)$")


def settle(balances: dict[str, float]) -> list[tuple[str, str, float]]:
    """Remboursements les moins nombreux possible : le plus gros débiteur paie le plus gros créancier."""
    debt = sorted([[n, -b] for n, b in balances.items() if b < -0.005], key=lambda x: -x[1])
    cred = sorted([[n, b] for n, b in balances.items() if b > 0.005], key=lambda x: -x[1])
    out = []
    i = j = 0
    while i < len(debt) and j < len(cred):
        x = min(debt[i][1], cred[j][1])
        out.append((debt[i][0], cred[j][0], x))
        debt[i][1] -= x
        cred[j][1] -= x
        if debt[i][1] < 0.005:
            i += 1
        if cred[j][1] < 0.005:
            j += 1
    return out


@register
class SplitExpenses(TransformTool):
    id = "split-expenses"
    name = "Partage de dépenses entre amis"
    category = CAT
    description = ("Vacances, colocation, cadeau commun : notez qui a payé quoi, OpenToolbox calcule qui doit "
                   "combien à qui, avec le moins de virements possible.")
    keywords = "partager dépenses comptes tricount qui doit combien rembourser vacances colocation équilibrer"
    input_label = "Dépenses (une par ligne)"
    placeholder = ("Arthur 120 courses\nMarie 60 essence\nPaul 45 restaurant pour Arthur, Paul\n\n"
                   "« pour … » : seulement ces personnes partagent la dépense")
    options = [Opt("people", "Participants (s'ils n'ont rien payé)", "str", "", placeholder="Léa, Tom")]

    def transform(self, text, o):
        people: dict[str, str] = {}

        def person(n: str) -> str:
            key = n.strip().casefold()
            people.setdefault(key, n.strip())
            return key

        for n in o["people"].split(","):
            if n.strip():
                person(n)
        expenses = []
        for ln in text.splitlines():
            if not ln.strip() or ln.strip().startswith(("«", "#")):
                continue
            m = LINE.match(ln)
            if not m:
                raise ToolError(tr("ligne incomprise : « {strip} » (attendu : Nom montant [description] [pour Nom, Nom])", strip=ln.strip()))
            payer = person(m.group("who"))
            amount = float(m.group("amount").replace(",", "."))
            rest = m.group("rest")
            share = None
            fm = re.search(r"\b(?:pour|for)\s+(.+)$", rest, re.IGNORECASE)
            if fm:
                share = [person(x) for x in re.split(r",|\b(?:et|and)\b", fm.group(1)) if x.strip()]
                rest = rest[:fm.start()].strip()
            expenses.append((payer, amount, rest, share))
        if not expenses:
            return tr("Saisissez les dépenses : « Nom montant description », une par ligne.")
        bal = {k: 0.0 for k in people}
        for payer, amount, _, share in expenses:
            who = share or list(people)
            bal[payer] += amount
            for w in who:
                bal[w] -= amount / len(who)
        total = sum(a for _, a, _, _ in expenses)
        lines = [tr("Total des dépenses : {euros_total} pour {len_people} personne(s)", euros_total=euros(total, 2), len_people=len(people)), ""]
        for k, b in sorted(bal.items(), key=lambda x: -x[1]):
            paid = sum(a for p, a, _, _ in expenses if p == k)
            lines.append(tr("  {people:<14} a payé {euros_paid:>11}   solde {v}{euros}", people=people[k], euros_paid=euros(paid, 2), v='+' if b >= 0 else '−', euros=euros(abs(b), 2)))
        moves = settle(bal)
        lines += ["", "Remboursements :" if moves else tr("Tout le monde est à l'équilibre.")]
        lines += [f"  {people[a]} → {people[b]} : {euros(x, 2)}" for a, b, x in moves]
        return "\n".join(lines)


# --------------------------------------------------------------------------- coût d'un trajet


@register
class TripCost(GeneratorTool):
    id = "trip-cost"
    name = "Coût d'un trajet en voiture"
    category = CAT
    description = ("Calcule le coût d'un trajet en voiture thermique ou électrique : carburant ou recharge, péages, "
                   "et le prix par passager pour un covoiturage.")
    keywords = "trajet voiture coût essence diesel carburant électrique recharge péage covoiturage partage frais route"
    options = [
        Opt("km", "Distance (aller)", "float", 300, minimum=1, maximum=20_000, step=10, suffix=" km"),
        Opt("back", "Aller-retour", "bool", True),
        Opt("energy", "Motorisation", "choice", "fuel", [("fuel", "Essence / diesel"), ("ev", "Électrique")]),
        Opt("cons", "Consommation", "float", 6.5, minimum=1, maximum=40, step=0.1, suffix=" L ou kWh / 100 km"),
        Opt("price", "Prix", "float", 1.80, minimum=0.01, maximum=5, step=0.01, suffix=" € par L ou kWh",
            help="Électrique : ≈ 0,25 € à la maison, 0,45 à 0,70 € sur borne rapide."),
        Opt("tolls", "Péages (aller)", "float", 0, minimum=0, maximum=1_000, step=1, suffix=" €"),
        Opt("people", "Personnes dans la voiture", "int", 1, minimum=1, maximum=9),
        Opt("wear", "Compter l'usure du véhicule (entretien, pneus : ≈ 0,10 €/km)", "bool", False),
    ]

    def generate(self, o):
        km = o["km"] * (2 if o["back"] else 1)
        energy = km * o["cons"] / 100
        cost_energy = energy * o["price"]
        tolls = o["tolls"] * (2 if o["back"] else 1)
        wear = km * 0.10 if o["wear"] else 0.0
        total = cost_energy + tolls + wear
        unit = "L" if o["energy"] == "fuel" else "kWh"
        lines = [f"Distance totale        {num(km, 0)} km",
                 f"{'Carburant' if unit == 'L' else 'Électricité'}            {num(energy, 1)} {unit} → {euros(cost_energy, 2)}",
                 tr("Péages                 {euros_tolls}", euros_tolls=euros(tolls, 2))]
        if wear:
            lines.append(tr("Usure du véhicule      {euros_wear}", euros_wear=euros(wear, 2)))
        lines += ["", tr("COÛT TOTAL             {euros_total}  ({euros} par km)", euros_total=euros(total, 2), euros=euros(total / km, 3))]
        if o["people"] > 1:
            lines.append(tr("Par personne ({people})       {euros}", people=o['people'], euros=euros(total / o['people'], 2)))
        lines += ["", tr("Pour vos frais réels aux impôts, utilisez plutôt « Frais kilométriques (barème fiscal) ».")]
        return "\n".join(lines)

