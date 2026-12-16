"""Calculs français : résultats comparés à des valeurs calculées à la main à partir des barèmes officiels.

    python tests/calculs_test.py

Chaque cas donne son calcul en commentaire : un barème mal recopié, une tranche oubliée ou une formule modifiée par
erreur fait échouer le test (code 1). À la mise à jour annuelle des barèmes, recalculer ces valeurs à la main (ou
avec les simulateurs officiels), jamais en recopiant le résultat du programme.

Sources des barèmes de 2026 (revenus 2025) : service-public.gouv.fr (barème, A18045), aide-mémoire IR 2026 de la DGFiP
(abattements 10 %), CGI art. 150 VC (abattements plus-values), art. 1609 nonies G (surtaxe), art. 219 (IS),
arrêté du 28 février 2020 modifié (émoluments des notaires), BOI-BAREME-000001 (barème kilométrique).
"""
from __future__ import annotations

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.tools.utilitaires import calculatrices as calc  # noqa: E402
from opentoolbox.tools.utilitaires import calculs_fr as fr  # noqa: E402
from opentoolbox.tools.utilitaires import calculs_fr_social as plus  # noqa: E402

failures: list[str] = []


def check(label: str, got: float, want: float, tol: float = 0.01) -> None:
    if abs(got - want) > tol:
        failures.append(f"{label} : {got:.2f} au lieu de {want:.2f}")


# --------------------------------------------------------------------------- impôt sur le revenu 2026
# Célibataire, 30 000 € de salaires : 30 000 − 10 % = 27 000 € ; 1 part.
# (27 000 − 11 600) × 11 % = 1 694 € ; décote (impôt < 1 982 €) : 897 − 45,25 % × 1 694 = 130,465 €.
r = fr.compute_income_tax(30_000, 0, 0, 0, "single", 0, False)
check("IR célibataire 30 000 : revenu", r["revenu"], 27_000)
check("IR célibataire 30 000 : impôt brut", r["brut"], 1_694)
check("IR célibataire 30 000 : décote", r["decote"], 130.465)
check("IR célibataire 30 000 : impôt net", r["net"], 1_563.535)
check("IR célibataire 30 000 : TMI", r["tmi"], 0.11, 1e-9)

# Couple, 40 000 + 30 000 €, 2 enfants : 36 000 + 27 000 = 63 000 € ; 3 parts ; quotient 21 000 €.
# (21 000 − 11 600) × 11 % = 1 034 € × 3 = 3 102 €. Sans enfants (2 parts) : quotient 31 500 €
# → 17 979 × 11 % + 1 921 × 30 % = 2 553,99 € × 2 = 5 107,98 € ; plafond 2 × 1 807 = 3 614 € ;
# 5 107,98 − 3 614 = 1 493,98 € < 3 102 € : pas de plafonnement. Décote (< 3 277 €) : 1 483 − 45,25 % × 3 102 = 79,345 €.
r = fr.compute_income_tax(40_000, 30_000, 0, 0, "couple", 2, False)
check("IR couple 2 enfants : parts", r["parts"], 3, 1e-9)
check("IR couple 2 enfants : impôt brut", r["brut"], 3_102)
check("IR couple 2 enfants : impôt net", r["net"], 3_022.655)
if r["plafonne"]:
    failures.append("IR couple 2 enfants : plafonnement appliqué à tort")

# Célibataire, 150 000 €, 1 enfant : abattement plafonné à 14 555 € → 135 445 € ; 1,5 part ; quotient 90 296,67 €.
# Par part : 1 977,69 + 54 998 × 30 % (16 499,40) + 5 719,667 × 41 % (2 345,063) = 20 822,153 € × 1,5 = 31 233,23 €.
# Sans l'enfant (1 part) : 1 977,69 + 16 499,40 + 50 868 × 41 % (20 855,88) = 39 332,97 € ; − 1 807 = 37 525,97 €
# > 31 233,23 € : le quotient familial est plafonné, impôt brut 37 525,97 €.
r = fr.compute_income_tax(150_000, 0, 0, 0, "single", 1, False)
check("IR plafonnement : revenu", r["revenu"], 135_445)
check("IR plafonnement : impôt brut", r["brut"], 37_525.97)
if not r["plafonne"]:
    failures.append("IR plafonnement : plafonnement non appliqué")
check("IR plafonnement : TMI", r["tmi"], 0.41, 1e-9)

# Retraité seul, 20 000 € de pension : abattement 2 000 € (entre 454 et 4 439 €) → 18 000 € ;
# (18 000 − 11 600) × 11 % = 704 € ; décote 897 − 45,25 % × 704 = 578,44 € ; net 125,56 €.
r = fr.compute_income_tax(0, 0, 20_000, 0, "single", 0, False)
check("IR retraité : revenu", r["revenu"], 18_000)
check("IR retraité : impôt net", r["net"], 125.56)

# Petit revenu : 12 000 € de salaire → 10 800 € < 11 600 € : aucun impôt.
check("IR sous le seuil", fr.compute_income_tax(12_000, 0, 0, 0, "single", 0, False)["du"], 0)

# --------------------------------------------------------------------------- barème kilométrique
# Voiture 5 CV, 10 000 km (tranche 5 001-20 000) : 10 000 × 0,357 + 1 395 = 4 965 € ; électrique : × 1,20 = 5 958 €.
check("IK 5 CV 10 000 km", fr.mileage_allowance(10_000, "voiture", "5", False)[0], 4_965)
check("IK 5 CV 10 000 km électrique", fr.mileage_allowance(10_000, "voiture", "5", True)[0], 5_958)
# Voiture 3 CV, 4 000 km : 4 000 × 0,529 = 2 116 € ; 7 CV et plus, 25 000 km : 25 000 × 0,470 = 11 750 €.
check("IK 3 CV 4 000 km", fr.mileage_allowance(4_000, "voiture", "3", False)[0], 2_116)
check("IK 7 CV 25 000 km", fr.mileage_allowance(25_000, "voiture", "7", False)[0], 11_750)

# --------------------------------------------------------------------------- impôt sur les sociétés
# 100 000 € : 42 500 × 15 % + 57 500 × 25 % = 6 375 + 14 375 = 20 750 €.
check("IS 100 000", plus.corporate_tax(100_000), 20_750)
check("IS 30 000", plus.corporate_tax(30_000), 4_500)

# --------------------------------------------------------------------------- plus-values immobilières
# Abattements (impôt, prélèvements sociaux) : 6 % et 1,65 % par an de la 6e à la 21e année ; 22e : 4 % et 1,60 % ;
# prélèvements sociaux : 9 % par an de la 23e à la 30e.
for years, ir, ps in ((5, 0, 0), (10, 0.30, 0.0825), (22, 1.0, 0.28), (25, 1.0, 0.55), (30, 1.0, 1.0)):
    got = plus.pv_abatements(years)
    check(f"abattement PV {years} ans (impôt)", got[0], ir, 1e-9)
    check(f"abattement PV {years} ans (prélèvements sociaux)", got[1], ps, 1e-9)
# Surtaxe : 55 000 € → 2 % × 55 000 − (60 000 − 55 000) / 20 = 1 100 − 250 = 850 € ; 80 000 € → 1 600 € ;
# 105 000 € → 3 150 − 500 = 2 650 € ; 300 000 € → 6 % = 18 000 € ; 50 000 € → 0.
for base, want in ((50_000, 0), (55_000, 850), (80_000, 1_600), (105_000, 2_650), (300_000, 18_000)):
    check(f"surtaxe PV {base}", plus.pv_surtax(base), want)

# --------------------------------------------------------------------------- frais de notaire (ancien, 200 000 €)
# Droits : 5 % × 200 000 = 10 000 + 1,2 % = 2 400 + frais d'assiette 2,37 % × 10 000 = 237 → 12 637 €.
# Émoluments HT : 6 500 × 3,870 % (251,55) + 10 500 × 1,596 % (167,58) + 43 000 × 1,064 % (457,52)
# + 140 000 × 0,799 % (1 118,60) = 1 995,25 € ; TTC (20 %) 2 394,30 €. CSI 0,1 % = 200 €. Débours forfaitaires 1 200 €.
n = plus.notary_fees(200_000, False, 0.05)
check("notaire : droits", n["taxes"], 12_637)
check("notaire : émoluments TTC", n["emoluments"], 2_394.30)
check("notaire : CSI", n["csi"], 200)
check("notaire : total", n["total"], 16_431.30)
# Neuf : 0,715 % × 200 000 = 1 430 € de droits.
check("notaire neuf : droits", plus.notary_fees(200_000, True, 0.05)["taxes"], 1_430)

# --------------------------------------------------------------------------- indemnité de licenciement
# 12 ans, salaire de référence 3 000 € : 3 000 × (10 × 1/4 + 2 × 1/3) = 7 500 + 2 000 = 9 500 €.
tool = fr.SeverancePay()
out = tool.generate({"years": 12, "months": 0, "avg12": 3_000, "avg3": 2_800})
if "9 500,00 €" not in out:
    failures.append("indemnité de licenciement 12 ans × 3 000 € : 9 500,00 € attendu")

# --------------------------------------------------------------------------- calculs du quotidien
# TVA : 100 € HT à 20 % → 20 € de TVA, 120 € TTC ; 211 € TTC à 5,5 % → 211 / 1,055 = 200 € HT, 11 € de TVA.
check("TVA depuis HT", calc.vat(100, 20, False)[2], 120)
ht, tva, ttc = calc.vat(211, 5.5, True)
check("TVA depuis TTC : HT", ht, 200)
check("TVA depuis TTC : TVA", tva, 11)
# A = 200, B = 250, 15 % : 30 ; 230 ; 170 ; évolution +25 % ; A = 80 % de B ; avant hausse : 200 / 1,15 = 173,913.
pc = calc.percents(200, 250, 15)
for k, want in (("part", 30), ("plus", 230), ("minus", 170), ("change", 25), ("share", 80), ("before", 173.913)):
    check(f"pourcentages : {k}", pc[k], want, 0.001)
if calc.percents(0, 0, -100)["change"] is not None or calc.percents(0, 0, -100)["before"] is not None:
    failures.append("pourcentages : division par zéro non évitée")
# Addition 120 € + 10 % de pourboire = 132 €, à 4 : 33 €.
check("addition : par personne", calc.split_bill(120, 4, 10)[1], 33)
# Trajet aller-retour 450 km à 6,5 L/100 et 1,85 €/L, péage 20 € par trajet, 2 personnes :
# 900 km, 58,5 L, 58,5 × 1,85 = 108,225 € + 2 × 20 € = 148,225 € ; 74,1125 € chacun.
d, fuel, cost, per = calc.trip_cost(450, 6.5, 1.85, 20, 2, True)
check("trajet : distance", d, 900)
check("trajet : litres", fuel, 58.5)
check("trajet : coût", cost, 148.225, 0.001)
check("trajet : par personne", per, 74.1125, 0.001)
# Salaire : 2 500 € brut × 12, 22 % de cotisations → 30 000 € brut, 23 400 € net, 21 060 € après 10 % d'impôt ;
# dans l'autre sens, 1 950 € net × 12 / 0,78 = 30 000 € brut.
g, net, after = calc.salary(2_500, "bm", 0.22, 12, 10)
check("salaire : brut annuel", g, 30_000)
check("salaire : net annuel", net, 23_400)
check("salaire : après impôt", after, 21_060)
check("salaire : net → brut", calc.salary(1_950, "nm", 0.22, 12, 0)[0], 30_000)

# --------------------------------------------------------------------------- prêt et épargne
# 10 000 € à 12 % sur 1 an : i = 1 %/mois, 10 000 × 0,01 / (1 − 1,01^−12) = 888,49 € ; intérêts 12 × 888,4879 − 10 000.
lo = calc.loan(10_000, 12, 1, 0)
check("prêt 12 % 1 an : mensualité", lo["payment"], 888.49)
check("prêt 12 % 1 an : intérêts", lo["interest"], 661.85)
check("prêt 12 % 1 an : intérêts de l'échéancier", lo["schedule"][0][1], 661.85)
check("prêt 12 % 1 an : capital restant", lo["schedule"][-1][3], 0)
# 200 000 € à 3,5 % sur 20 ans : 1 159,92 €/mois (valeur publiée par tous les simulateurs bancaires) ;
# assurance 0,30 % du capital : 200 000 × 0,003 / 12 = 50 €/mois, 12 000 € sur 20 ans.
lo = calc.loan(200_000, 3.5, 20, 0.30)
check("prêt immobilier : mensualité", lo["payment"], 1_159.92)
check("prêt immobilier : assurance", lo["insurance"], 50)
check("prêt immobilier : assurance totale", lo["insurance_total"], 12_000)
check("prêt immobilier : capital total remboursé", sum(r[2] for r in lo["schedule"]), 200_000)
check("prêt à taux zéro : mensualité", calc.loan(12_000, 0, 1, 0)["payment"], 1_000)
# Épargne : 12,682503 %/an = 1 %/mois exactement ; 100 €/mois pendant 1 an : 100 × (1,01^12 − 1) / 0,01 = 1 268,25 €.
check("épargne : capital", calc.savings(0, 100, 12.682503013197, 1)[-1][2], 1_268.25)
check("épargne sans intérêt : capital", calc.savings(1_000, 100, 0, 10)[-1][2], 13_000)
check("épargne sans intérêt : versé", calc.savings(1_000, 100, 0, 10)[-1][1], 13_000)

# --------------------------------------------------------------------------- maths, sciences, quotidien (v1.11)
from opentoolbox.tools.texte import web  # noqa: E402
from opentoolbox.tools.texte.outils import rail_fence  # noqa: E402
from opentoolbox.tools.utilitaires import quotidien as quot, sciences as sci  # noqa: E402


def same(label: str, got, want) -> None:
    if got != want:
        failures.append(f"{label} : {got!r} au lieu de {want!r}")


# Références produites par `openssl passwd -apr1 -salt …` et `printf secret | openssl dgst -sha1 -binary | base64`.
same("apr1 secret", web.apr1("secret", "8sFt66rZ"), "$apr1$8sFt66rZ$eup.HOtZcQ/VrnApBM3rR/")
same("apr1 UTF-8", web.apr1("mot de passe é", "abc"), "$apr1$abc$nxarL4m2LkenHf948DZf01")
same("htpasswd SHA-1", web.htpasswd_sha1("secret"), "{SHA}5en6G6MezRroT3XKqkdPOmY/BfQ=")
same("punycode", web.idna_convert("café.fr", "auto"), "xn--caf-dma.fr")
same("punycode inverse", web.idna_convert("xn--caf-dma.fr", "auto"), "café.fr")
same("punycode adresse web", web.idna_convert("https://bücher.example/a", "enc"), "https://xn--bcher-kva.example/a")
# Exemple classique de Wikipédia (3 rails).
same("rail fence", rail_fence("WEAREDISCOVEREDFLEEATONCE", 3), "WECRLTEERDSOEEFEAOCAIVDEN")
same("rail fence aller-retour", rail_fence(rail_fence("Bonjour le monde", 4), 4, True), "Bonjour le monde")
# 84 = 2²·3·7, 36 = 2²·3², 120 = 2³·3·5 : PGCD 2²·3 = 12, PPCM 2³·3²·5·7 = 2 520.
same("PGCD / PPCM", sci.gcd_lcm([84, 36, 120]), (12, 2520))
same("facteurs premiers 360", sci.prime_factors(360), [(2, 3), (3, 2), (5, 1)])
same("facteurs premiers d'un premier", sci.prime_factors(97), [(97, 1)])
# x² − 3x + 2 = (x − 1)(x − 2) ; x² + 2x + 5 : Δ = −16, x = −1 ± 2i.
same("2nd degré réel", sci.quadratic(1, -3, 2), (1, [1 + 0j, 2 + 0j]))
same("2nd degré complexe", sci.quadratic(1, 2, 5), (-16, [-1 - 2j, -1 + 2j]))
# Série 2 4 4 4 5 5 7 9 : moyenne 5, écart-type (population) 2, médiane 4,5, mode 4.
st = sci.stats_summary([2, 4, 4, 4, 5, 5, 7, 9])
check("stats : moyenne", st["mean"], 5)
check("stats : écart-type", st["pstdev"], 2)
check("stats : médiane", st["median"], 4.5)
same("stats : mode", st["modes"], [4])
same("stats : pas de mode", sci.stats_summary([1, 2, 3])["modes"], [])
check("résistance 4k7", sci.parse_ohms("4k7"), 4700)
check("résistance 2,2 MΩ", sci.parse_ohms("2,2 MΩ"), 2_200_000)
check("résistance 1R5", sci.parse_ohms("1R5"), 1.5)
same("couleurs 4,7 kΩ", sci.resistor_bands(4700, 2)[0], ["jaune", "violet", "rouge"])
same("couleurs 4,7 kΩ 5 anneaux", sci.resistor_bands(4700, 3)[0], ["jaune", "violet", "noir", "marron"])
same("couleurs 0,47 Ω", sci.resistor_bands(0.47, 2)[0], ["jaune", "violet", "argent"])
check("loi d'Ohm : I = 12 / 220", sci.ohm_law(12, 0, 220)[1], 0.054545, 1e-6)
check("chute libre 20 m : √(40 / 9,80665)", sci.free_fall(20)[0], 2.0196, 1e-4)
check("demi-vie : 2 demi-vies", sci.remaining(100, 30, 60), 25)
# Paris (48,86 N ; 2,35 E), 21 juin 2026 : lever 5 h 47, coucher 21 h 58 heure d'été (UTC + 2), valeurs des éphémérides publiées (à vérifier sur imcce.fr à la mise à jour).
_, rise, sset, _ = sci.sun_times(datetime.date(2026, 6, 21), 48.86, 2.35)
check("lever du soleil Paris (min UTC)", rise.hour * 60 + rise.minute, 3 * 60 + 47, 2)
check("coucher du soleil Paris (min UTC)", sset.hour * 60 + sset.minute, 19 * 60 + 58, 2)
same("jour polaire au Svalbard", sci.sun_times(datetime.date(2026, 6, 21), 78.2, 15.6)[3], "day")
# Pleine lune du 24 novembre 2026 (vers 15 h UTC) : la phase moyenne la place à quelques heures près.
_, lit, phase = sci.moon_phase(datetime.datetime(2026, 11, 24, 15, tzinfo=datetime.timezone.utc))
same("pleine lune", phase, "Pleine lune")
check("pleine lune éclairée", lit, 1, 0.01)
# 8 h 30 → 12 h (3 h 30) + 13 h 30 → 17 h 45 (4 h 15) = 7 h 45 ; 22 h → 6 h passe minuit : 8 h.
same("pointage", quot.parse_timesheet("Lundi 8h30-12h 13h30-17h45\nNuit 22h-6h\n2026-06-21 8h-12h"),
     [("Lundi", 465), ("Nuit", 480), ("2026-06-21", 240)])
# 60 kWh de 20 à 80 % = 36 kWh dans la batterie, 40 kWh au réseau à 90 %, 40 / 7,4 = 5,405 h, 40 × 0,25 = 10 €.
g, h, c = quot.charge(60, 20, 80, 7.4, 90, 0.25)
check("recharge : énergie", g, 40)
check("recharge : durée", h, 5.405, 0.001)
check("recharge : coût", c, 10)

# Événement .ics : texte échappé, journée entière (fin = lendemain), rappel, lignes de 75 octets au plus.
_ics = quot.ics_event("Réunion; budget, 2027", datetime.datetime(2026, 6, 21), datetime.datetime(2026, 6, 22), True,
                      "", "é" * 80, 15, "x@opentoolbox", datetime.datetime(2026, 1, 1))
same("ics : titre échappé", "SUMMARY:Réunion\\; budget\\, 2027" in _ics, True)
same("ics : journée entière", "DTSTART;VALUE=DATE:20260621\r\nDTEND;VALUE=DATE:20260623" in _ics, True)
same("ics : rappel", "TRIGGER:-PT15M" in _ics, True)
same("ics : lignes pliées", max(len(x.encode()) for x in _ics.split("\r\n")) <= 75, True)
same("ics : dépliage", "".join(_ics.split("\r\n ")).count("é" * 80), 1)
same("ics : date française", quot.parse_when("21/06/2026 14h30"), datetime.datetime(2026, 6, 21, 14, 30))

# --------------------------------------------------------------------------- barèmes périmés
if fr.stale_note(datetime.date(fr.BAREMES_ANNEE, 12, 31)):
    failures.append("avertissement de barème affiché pendant l'année du barème")
if not fr.stale_note(datetime.date(fr.BAREMES_ANNEE + 1, 1, 2)):
    failures.append("aucun avertissement l'année suivant le barème")

for f in failures:
    print(f"✖ {f}")
print("calculs français : " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
sys.exit(1 if failures else 0)
