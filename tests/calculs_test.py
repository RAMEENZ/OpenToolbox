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

# --------------------------------------------------------------------------- barèmes périmés
if fr.stale_note(datetime.date(fr.BAREMES_ANNEE, 12, 31)):
    failures.append("avertissement de barème affiché pendant l'année du barème")
if not fr.stale_note(datetime.date(fr.BAREMES_ANNEE + 1, 1, 2)):
    failures.append("aucun avertissement l'année suivant le barème")

for f in failures:
    print(f"✖ {f}")
print("calculs français : " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
sys.exit(1 if failures else 0)
