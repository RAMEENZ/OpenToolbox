"""Utilitaires du quotidien : calculatrice, TVA et pourcentages, prêt, épargne, fuseaux horaires, minuteur, bloc-notes."""
from __future__ import annotations

import ast
import datetime as dt
import math
import operator
import time

from PySide6.QtCore import QDate, QDateTime, QSettings, Qt, QTime, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox, QDateTimeEdit, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit,
    QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QTimeEdit, QVBoxLayout, QWidget,
)

from ...core import Opt, Tool, ToolError, header, notify, panel
from .. import register
from ..texte.essentiels import TransformTool
from .essentiels import fmt_num
from ...i18n import N_, num, tr

CAT = "Utilitaires"


def money(x: float) -> str:
    return num(f"{x:,.2f}") + " €"


def spin(lo=0.0, hi=1e12, val=0.0, dec=2, suffix="", step=1.0) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setValue(val)
    s.setSuffix(suffix)
    s.setSingleStep(step)
    s.setGroupSeparatorShown(True)
    s.setMinimumWidth(160)
    return s


def result_label() -> QLabel:
    lab = QLabel()
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    lab.setStyleSheet("font-size: 15px; padding: 8px 0;")
    return lab


# --------------------------------------------------------------------------- calculatrice

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg,
       ast.UAdd: operator.pos}
FUNCS = {"sqrt": math.sqrt, "racine": math.sqrt, "abs": abs, "round": round, "arrondi": round, "sin": math.sin,
         "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan, "log": math.log10,
         "ln": math.log, "exp": math.exp, "floor": math.floor, "ceil": math.ceil, "fact": math.factorial,
         "min": min, "max": max, "deg": math.degrees, "rad": math.radians}
CONSTS = {"pi": math.pi, "π": math.pi, "e": math.e, "tau": math.tau}


MAX_DIGITS = 3000


def check_size(v):
    """Refuse les entiers géants (calcul lent, affichage impossible au-delà de 4300 chiffres)."""
    if isinstance(v, int) and v.bit_length() > MAX_DIGITS * 3.33:
        raise ToolError(tr("nombre trop grand."))
    return v


def safe_eval(expr: str, variables: dict) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow):
                # estime la taille du résultat avant de calculer (évite de figer l'application)
                if abs(b) > 10000 or (abs(a) > 1 and abs(b) * math.log10(abs(a)) > MAX_DIGITS):
                    raise ToolError(tr("nombre trop grand."))
                if a < 0 and b != int(b):
                    raise ToolError(tr("puissance non entière d'un nombre négatif : pas de résultat réel."))
            res = OPS[type(n.op)](a, b)
            check_size(res)
            return res
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return check_size(OPS[type(n.op)](ev(n.operand)))
        if isinstance(n, ast.Name):
            if n.id in variables:
                return variables[n.id]
            if n.id in CONSTS:
                return CONSTS[n.id]
            raise ToolError(tr("variable inconnue : {id}", id=n.id))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
            args = [ev(a) for a in n.args]
            if n.func.id == "fact" and args and args[0] > 1000:
                raise ToolError(tr("factorielle trop grande."))
            return check_size(FUNCS[n.func.id](*args))
        raise ToolError(tr("expression non reconnue."))

    e = expr.replace("×", "*").replace("÷", "/").replace("^", "**").replace("²", "**2").replace("³", "**3")
    e = e.replace("√", "sqrt")
    import re

    e = re.sub(r"(\d)\s+(?=\d{3}\b)", r"\1", e)  # 1 000 000 → 1000000
    e = re.sub(r"(\d),(\d)", r"\1.\2", e)  # virgule décimale
    e = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", e)
    try:
        tree = ast.parse(e, mode="eval")
    except SyntaxError:
        raise ToolError(tr("expression incomplète."))
    except (MemoryError, RecursionError):  # expression démesurée (milliers de termes imbriqués)
        raise ToolError(tr("expression trop longue ou trop imbriquée."))
    try:
        return ev(tree)
    except ZeroDivisionError:
        raise ToolError(tr("division par zéro."))
    except (OverflowError, ValueError, TypeError, RecursionError) as ex:
        raise ToolError(tr("calcul impossible : {ex}", ex=ex))


@register
class Calculator(TransformTool):
    id = "calculator"
    name = "Calculatrice"
    category = CAT
    description = ("Une ligne = un calcul. Fonctions (sqrt, sin, log…), pourcentages, variables (« tva = 20 % ») et "
                   "« ans » pour le résultat précédent.")
    keywords = "calculatrice calcul calculer opération math scientifique"
    placeholder = "prix = 49,90\nprix * 3\nans - 10 %\nsqrt(2)^2 + 2×π"
    input_label = "Calculs"
    output_label = "Résultats"

    def transform(self, text, o):
        import re

        variables: dict = {}
        out = []
        for line in text.splitlines():
            t = line.split("#", 1)[0].strip()
            if not t:
                out.append("")
                continue
            m = re.fullmatch(r"([A-Za-zÀ-ÿ_]\w*)\s*=\s*(.+)", t)
            try:
                if m:
                    v = safe_eval(m.group(2), variables)
                    variables[m.group(1)] = v
                else:
                    # « 100 - 10 % » = 100 moins 10 % de 100
                    pm = re.fullmatch(r"(.+?)\s*([+-])\s*(\d+(?:[.,]\d+)?)\s*%", t)
                    if pm:
                        base = safe_eval(pm.group(1), variables)
                        pct = float(pm.group(3).replace(",", ".")) / 100
                        v = base * (1 + pct if pm.group(2) == "+" else 1 - pct)
                    else:
                        v = safe_eval(t, variables)
                variables["ans"] = v
                out.append("= " + (fmt_num(v) if isinstance(v, float) else num(f"{v:,}")))
            except ToolError as e:
                out.append(f"⚠ {e}")
        return "\n".join(out)


# --------------------------------------------------------------------------- calculs du quotidien
# Fonctions pures (testées dans tests/calculs_test.py) ; les pages ne font qu'afficher leurs résultats.


def vat(amount: float, rate_pct: float, from_ttc: bool) -> tuple[float, float, float]:
    """(HT, TVA, TTC) d'un montant HT ou TTC."""
    r = rate_pct / 100
    ht, ttc = (amount / (1 + r), amount) if from_ttc else (amount, amount * (1 + r))
    return ht, ttc - ht, ttc


def percents(a: float, b: float, p: float) -> dict[str, float | None]:
    """p % de a, a ± p %, évolution de a vers b (%), part de a dans b (%), valeur avant une hausse de p % ayant donné a."""
    return {"part": a * p / 100, "plus": a * (1 + p / 100), "minus": a * (1 - p / 100),
            "change": (b - a) / abs(a) * 100 if a else None, "share": a / b * 100 if b else None,
            "before": a / (1 + p / 100) if p != -100 else None}


def split_bill(total: float, people: int, tip_pct: float) -> tuple[float, float]:
    """(total avec pourboire, part de chacun)."""
    t = total * (1 + tip_pct / 100)
    return t, t / people


def trip_cost(km: float, l_per_100: float, price_l: float, tolls: float, people: int,
              round_trip: bool) -> tuple[float, float, float, float]:
    """(distance parcourue, litres, coût total, coût par personne) ; péages comptés à chaque trajet."""
    legs = 2 if round_trip else 1
    d = km * legs
    fuel = d * l_per_100 / 100
    cost = fuel * price_l + tolls * legs
    return d, fuel, cost, cost / people


def salary(amount: float, kind: str, charges: float, months: int, tax_pct: float) -> tuple[float, float, float]:
    """(brut, net avant impôt, net après impôt) annuels ; kind : bm, ba, nm ou na (brut/net, mensuel/annuel)."""
    if kind not in ("bm", "ba", "nm", "na"):
        raise ValueError(kind)
    yearly = amount * months if kind.endswith("m") else amount
    gross = yearly if kind.startswith("b") else yearly / (1 - charges)
    net = gross * (1 - charges)
    return gross, net, net * (1 - tax_pct / 100)



@register
class EverydayCalcs(Tool):
    id = "everyday-calc"
    name = "Calculs du quotidien"
    category = CAT
    description = "TVA (HT ↔ TTC), pourcentages et évolutions, remises, partage d'addition et pourboire, coût d'un trajet, salaire brut ↔ net."
    keywords = "tva ht ttc pourcentage remise solde réduction évolution addition pourboire trajet essence salaire brut net"

    def create_widget(self):
        return EverydayPage(self)


class EverydayPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)
        self.updaters = []
        tabs.addTab(self.tab_tva(), "TVA")
        tabs.addTab(self.tab_pct(), tr("Pourcentages"))
        tabs.addTab(self.tab_bill(), tr("Addition"))
        tabs.addTab(self.tab_trip(), tr("Trajet"))
        tabs.addTab(self.tab_salary(), tr("Salaire"))
        for u in self.updaters:
            u()

    def _wire(self, fn, *widgets):
        for w in widgets:
            sig = getattr(w, "valueChanged", None) or getattr(w, "currentIndexChanged")
            sig.connect(fn)
        self.updaters.append(fn)

    def tab_tva(self):
        w = QWidget()
        f = QFormLayout(w)
        amount = spin(val=100, suffix=" €")
        kind = QComboBox()
        kind.addItem(tr("Montant hors taxes (HT)"), "ht")
        kind.addItem(tr("Montant toutes taxes comprises (TTC)"), "ttc")
        rate = QComboBox()
        for r, lab in ((20, tr("20 % (taux normal)")), (10, tr("10 % (restauration, travaux)")), (5.5, tr("5,5 % (alimentation, énergie)")),
                       (2.1, tr("2,1 % (médicaments, presse)")), (8.5, tr("8,5 % (DOM)")), (0, tr("0 %"))):
            rate.addItem(lab, r)
        res = result_label()
        f.addRow(tr("Montant"), amount)
        f.addRow(tr("Il s'agit du"), kind)
        f.addRow(tr("Taux de TVA"), rate)
        f.addRow(res)

        def upd():
            ht, tva, ttc = vat(amount.value(), rate.currentData(), kind.currentData() == "ttc")
            res.setText(tr("HT : <b>{money_ht}</b><br>TVA : <b>{money_tva}</b><br>TTC : <b>{money_ttc}</b>", money_ht=money(ht), money_tva=money(tva), money_ttc=money(ttc)))
        self._wire(upd, amount, kind, rate)
        return w

    def tab_pct(self):
        w = QWidget()
        v = QVBoxLayout(w)
        f = QFormLayout()
        a, b = spin(-1e12, val=200), spin(-1e12, val=250)
        p = spin(-1000, 1e6, 15, suffix=" %")
        f.addRow(tr("Valeur A"), a)
        f.addRow(tr("Valeur B"), b)
        f.addRow(tr("Pourcentage"), p)
        v.addLayout(f)
        res = result_label()
        v.addWidget(res)
        v.addStretch()

        def upd():
            P = p.value()
            r = percents(a.value(), b.value(), P)
            lines = [tr("{fmt_num_P} % de A = <b>{fmt_num}</b>", fmt_num_P=fmt_num(P), fmt_num=fmt_num(r['part'])),
                     f"A + {fmt_num(P)} % = <b>{fmt_num(r['plus'])}</b> &nbsp;•&nbsp; "
                     + tr("A − {P} % (remise) = <b>{minus}</b>", P=fmt_num(P), minus=fmt_num(r['minus']))]
            if r["change"] is not None:
                lines.append(tr("Évolution de A vers B : <b>{change} %</b>", change=num(f"{r['change']:+.2f}")))
            if r["share"] is not None:
                lines.append(tr("A représente <b>{fmt_num} %</b> de B", fmt_num=fmt_num(r['share'])))
            if r["before"] is not None:
                lines.append(tr("Valeur avant une hausse de {fmt_num_P} % ayant donné A : <b>{fmt_num}</b>", fmt_num_P=fmt_num(P), fmt_num=fmt_num(r['before'])))
            res.setText("<br>".join(lines))
        self._wire(upd, a, b, p)
        return w

    def tab_bill(self):
        w = QWidget()
        f = QFormLayout(w)
        total = spin(val=120, suffix=" €")
        people = QSpinBox()
        people.setRange(1, 1000)
        people.setValue(4)
        tip = spin(0, 100, 0, 0, " %")
        res = result_label()
        f.addRow(tr("Montant de l'addition"), total)
        f.addRow(tr("Nombre de personnes"), people)
        f.addRow(tr("Pourboire"), tip)
        f.addRow(res)

        def upd():
            t, per = split_bill(total.value(), people.value(), tip.value())
            res.setText(tr("Total avec pourboire : <b>{t}</b><br>Par personne : <b>{per}</b>", t=money(t), per=money(per))
                        + "<br><span style='color:gray'>" + tr("arrondi : {v}", v=money(math.ceil(per))) + "</span>")
        self._wire(upd, total, people, tip)
        return w

    def tab_trip(self):
        w = QWidget()
        f = QFormLayout(w)
        km = spin(val=450, suffix=" km", dec=0)
        conso = spin(0, 100, 6.5, 1, " L/100 km", 0.1)
        price = spin(0, 100, 1.85, 3, " €/L", 0.01)
        tolls = spin(val=0, suffix=" €")
        people = QSpinBox()
        people.setRange(1, 100)
        people.setValue(1)
        rt = QComboBox()
        rt.addItem(tr("Aller simple"), 1)
        rt.addItem(tr("Aller-retour"), 2)
        res = result_label()
        for lab, wd in ((tr("Distance"), km), (tr("Trajet"), rt), (tr("Consommation"), conso), (tr("Prix du carburant"), price),
                        (tr("Péages / parking"), tolls), (tr("Passagers (partage)"), people)):
            f.addRow(lab, wd)
        f.addRow(res)

        def upd():
            d, fuel, cost, per = trip_cost(km.value(), conso.value(), price.value(), tolls.value(), people.value(),
                                           rt.currentData() == 2)
            res.setText(tr("Carburant : <b>{fmt_num} L</b> pour {fmt_num_d} km<br>Coût total : <b>{money_cost}</b><br>Par personne : <b>{money_per}</b>", fmt_num=fmt_num(round(fuel, 1)), fmt_num_d=fmt_num(d), money_cost=money(cost), money_per=money(per)))
        self._wire(upd, km, conso, price, tolls, people, rt)
        return w

    def tab_salary(self):
        w = QWidget()
        f = QFormLayout(w)
        amount = spin(val=2500, suffix=" €")
        kind = QComboBox()
        for d, lab in (("bm", tr("Brut mensuel")), ("ba", tr("Brut annuel")), ("nm", tr("Net mensuel")), ("na", tr("Net annuel"))):
            kind.addItem(lab, d)
        status = QComboBox()
        for r, lab in ((0.22, tr("Salarié non-cadre (≈ 22 %)")), (0.25, tr("Cadre (≈ 25 %)")), (0.15, tr("Fonction publique (≈ 15 %)")),
                       (0.45, tr("Indépendant / micro (≈ 45 % du CA)")), (0.10, "Apprenti / stage (≈ 10 %)")):
            status.addItem(lab, r)
        months = QComboBox()
        months.addItem(tr("12 mois"), 12)
        months.addItem(tr("13 mois"), 13)
        tax = spin(0, 60, 0, 1, tr(" % (prélèvement à la source)"))
        res = result_label()
        for lab, wd in ((tr("Montant"), amount), (tr("Il s'agit du"), kind), (tr("Statut"), status), (tr("Versé sur"), months),
                        (tr("Taux d'impôt"), tax)):
            f.addRow(lab, wd)
        f.addRow(res)
        note = QLabel(tr("Estimation indicative : le net exact dépend de la convention collective et de la mutuelle."))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        f.addRow(note)

        def upd():
            m = months.currentData()
            gross_y, net_y, after = salary(amount.value(), kind.currentData(), status.currentData(), m, tax.value())
            res.setText(tr("Brut : <b>{m}</b> / mois • {y} / an", m=money(gross_y / m), y=money(gross_y)) + "<br>"
                        + tr("Net avant impôt : <b>{m}</b> / mois • {y} / an", m=money(net_y / m), y=money(net_y)) + "<br>"
                        + tr("Net après impôt : <b>{m}</b> / mois • {y} / an", m=money(after / m), y=money(after)) + "<br>"
                        + "<span style='color:gray'>" + tr("Horaire brut (35 h) : {v}", v=money(gross_y / 12 / 151.67))
                        + "</span>")
        self._wire(upd, amount, kind, status, months, tax)
        return w


# --------------------------------------------------------------------------- prêt et épargne


def loan(capital: float, rate_pct: float, years: int, insurance_pct: float) -> dict:
    """Prêt à mensualités constantes, assurance sur le capital initial.

    Renvoie payment (hors assurance), insurance (par mois), interest et insurance_total (sur la durée), et schedule :
    une ligne par année (année, intérêts payés, capital remboursé, capital restant).
    """
    n = years * 12
    i = rate_pct / 100 / 12
    pay = capital / n if i == 0 else capital * i / (1 - (1 + i) ** -n)
    ins = capital * insurance_pct / 100 / 12
    schedule, bal = [], capital
    for y in range(1, years + 1):
        yi = yp = 0.0
        for _ in range(12):
            it = bal * i
            bal -= pay - it
            yi += it
            yp += pay - it
        schedule.append((y, yi, yp, max(bal, 0.0)))
    return {"payment": pay, "insurance": ins, "interest": pay * n - capital, "insurance_total": ins * n,
            "schedule": schedule}


def savings(initial: float, monthly: float, rate_pct: float, years: int) -> list[tuple[int, float, float]]:
    """Épargne à intérêts composés (taux annuel converti en taux mensuel équivalent), versement en fin de mois.

    Une ligne par année : (année, total versé, capital).
    """
    bal = paid = initial
    r = (1 + rate_pct / 100) ** (1 / 12) - 1
    rows = []
    for y in range(1, years + 1):
        for _ in range(12):
            bal = bal * (1 + r) + monthly
            paid += monthly
        rows.append((y, paid, bal))
    return rows



@register
class LoanCalc(Tool):
    id = "loan"
    name = "Simulateur de prêt et d'épargne"
    category = CAT
    description = "Mensualités, coût total et tableau d'amortissement d'un emprunt ; capital final d'une épargne avec intérêts composés."
    keywords = "prêt crédit emprunt immobilier mensualité taux amortissement épargne intérêts composés placement livret"

    def create_widget(self):
        return LoanPage(self)


class LoanPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)
        # prêt
        w = QWidget()
        v = QVBoxLayout(w)
        f = QFormLayout()
        self.cap = spin(val=200000, suffix=" €", dec=0, step=1000)
        self.rate = spin(0, 30, 3.5, 2, " %", 0.05)
        self.years = QSpinBox()
        self.years.setRange(1, 40)
        self.years.setValue(20)
        self.years.setSuffix(" ans")
        self.ins = spin(0, 5, 0.30, 2, tr(" % (assurance)"), 0.01)
        for lab, wd in ((tr("Montant emprunté"), self.cap), (tr("Taux annuel"), self.rate), (tr("Durée"), self.years),
                        (tr("Assurance emprunteur"), self.ins)):
            f.addRow(lab, wd)
        v.addLayout(f)
        self.loan_res = result_label()
        v.addWidget(self.loan_res)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([tr("Année"), tr("Mensualité"), tr("Intérêts payés"), tr("Capital remboursé"), tr("Capital restant")])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        v.addWidget(self.table, 1)
        tabs.addTab(w, tr("Emprunt"))
        for s in (self.cap, self.rate, self.years, self.ins):
            s.valueChanged.connect(self.update_loan)
        # épargne
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        f2 = QFormLayout()
        self.init = spin(val=1000, suffix=" €", dec=0, step=100)
        self.monthly = spin(val=100, suffix=tr(" € / mois"), dec=0, step=10)
        self.srate = spin(-10, 50, 3.0, 2, tr(" % par an"), 0.1)
        self.syears = QSpinBox()
        self.syears.setRange(1, 80)
        self.syears.setValue(10)
        self.syears.setSuffix(" ans")
        for lab, wd in ((tr("Capital de départ"), self.init), (tr("Versement mensuel"), self.monthly), (tr("Rendement"), self.srate),
                        (tr("Durée"), self.syears)):
            f2.addRow(lab, wd)
        v2.addLayout(f2)
        self.save_res = result_label()
        v2.addWidget(self.save_res)
        self.stable = QTableWidget(0, 4)
        self.stable.setHorizontalHeaderLabels([tr("Année"), tr("Versé au total"), tr("Intérêts cumulés"), tr("Capital")])
        self.stable.horizontalHeader().setStretchLastSection(True)
        self.stable.verticalHeader().hide()
        self.stable.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        v2.addWidget(self.stable, 1)
        tabs.addTab(w2, tr("Épargne"))
        for s in (self.init, self.monthly, self.srate, self.syears):
            s.valueChanged.connect(self.update_savings)
        self.update_loan()
        self.update_savings()

    @staticmethod
    def _fill(table, rows):
        table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                it = QTableWidgetItem(val)
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                table.setItem(r, c, it)
        table.resizeColumnsToContents()

    def update_loan(self):
        r = loan(self.cap.value(), self.rate.value(), self.years.value(), self.ins.value())
        pay, ins, total_int, n = r["payment"], r["insurance"], r["interest"], self.years.value() * 12
        self.loan_res.setText(
            tr("Mensualité : <b>{p}</b> (dont assurance {i})", p=money(pay + ins), i=money(ins)) + "<br>"
            + tr("Coût des intérêts : <b>{c}</b> • assurance : {i}", c=money(total_int), i=money(ins * n)) + "<br>"
            + tr("Coût total du crédit : <b>{c}</b> • total remboursé : {t}", c=money(total_int + ins * n),
                 t=money(pay * n + ins * n)) + "<br><span style='color:gray'>"
            + tr("Revenus conseillés (endettement ≤ 35 %) : {v} / mois", v=money((pay + ins) / 0.35)) + "</span>")
        self._fill(self.table, [[str(y), money(pay + ins), money(yi), money(yp), money(bal)]
                                for y, yi, yp, bal in r["schedule"]])

    def update_savings(self):
        table = savings(self.init.value(), self.monthly.value(), self.srate.value(), self.syears.value())
        _, paid, bal = table[-1]
        rows = [[str(y), money(p), money(b - p), money(b)] for y, p, b in table]
        self.save_res.setText(tr("Capital final : <b>{money_bal}</b><br>Total versé : {money_paid} • intérêts gagnés : <b>{money}</b>", money_bal=money(bal), money_paid=money(paid), money=money(bal - paid)))
        self._fill(self.stable, rows)


# --------------------------------------------------------------------------- fuseaux horaires

CITIES = [(N_("Paris"), "Europe/Paris"), (N_("Londres"), "Europe/London"), (N_("New York"), "America/New_York"),
          (N_("Los Angeles"), "America/Los_Angeles"), (N_("Montréal"), "America/Toronto"), (N_("São Paulo"), "America/Sao_Paulo"),
          (N_("Mexico"), "America/Mexico_City"), (N_("Dakar"), "Africa/Dakar"), (N_("Casablanca"), "Africa/Casablanca"),
          (N_("Abidjan"), "Africa/Abidjan"), (N_("Le Caire"), "Africa/Cairo"), (N_("Johannesburg"), "Africa/Johannesburg"),
          (N_("Moscou"), "Europe/Moscow"), (N_("Dubaï"), "Asia/Dubai"), (N_("Mumbai"), "Asia/Kolkata"), (N_("Bangkok"), "Asia/Bangkok"),
          (N_("Pékin"), "Asia/Shanghai"), (N_("Singapour"), "Asia/Singapore"), (N_("Tokyo"), "Asia/Tokyo"), (N_("Sydney"), "Australia/Sydney"),
          (N_("Auckland"), "Pacific/Auckland"), (N_("La Réunion"), "Indian/Reunion"), (N_("Guadeloupe / Martinique"), "America/Martinique"),
          (N_("Nouméa"), "Pacific/Noumea"), (N_("Papeete"), "Pacific/Tahiti"), (N_("UTC"), "UTC")]


@register
class WorldClock(Tool):
    id = "timezones"
    name = "Horloge mondiale et fuseaux horaires"
    category = CAT
    description = "Quelle heure est-il à Tokyo ? Convertit une heure d'un fuseau à l'autre pour caler une réunion internationale."
    keywords = "fuseau horaire heure monde décalage horloge tokyo new york utc réunion"

    def create_widget(self):
        return WorldClockPage(self)


class WorldClockPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Heure de référence"))
        row = QHBoxLayout()
        self.when = QDateTimeEdit(QDateTime.currentDateTime())
        self.when.setDisplayFormat("dd/MM/yyyy HH:mm")
        # bornes des règles de fuseaux horaires connues ; au-delà, la conversion sort des dates représentables
        self.when.setDateTimeRange(QDateTime(QDate(1900, 1, 1), QTime(0, 0)), QDateTime(QDate(2200, 12, 31), QTime(23, 59)))
        self.when.setCalendarPopup(True)
        self.src = QComboBox()
        for name, tz in CITIES:
            self.src.addItem(tr(name), tz)
        local = self._local_tz()
        idx = self.src.findData(local)
        if idx < 0:
            self.src.insertItem(0, tr("Ici ({local})", local=local), local)
            idx = 0
        self.src.setCurrentIndex(idx)
        now = QPushButton(tr("Maintenant"))
        now.clicked.connect(lambda: (self.live.setChecked(True), self.tick()))
        self.live = QPushButton(tr("⏱ En direct"))
        self.live.setCheckable(True)
        self.live.setChecked(True)
        row.addWidget(self.when)
        row.addWidget(QLabel(tr("à")))
        row.addWidget(self.src, 1)
        row.addWidget(now)
        row.addWidget(self.live)
        bl.addLayout(row)
        lay.addWidget(box)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Ville"), tr("Heure"), tr("Décalage")])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self.table, 1)
        self.when.dateTimeChanged.connect(lambda: (self.live.setChecked(False), self.update()))
        self.src.currentIndexChanged.connect(self.update)
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.live.toggled.connect(self.update)
        self.update()

    @staticmethod
    def _local_tz() -> str:
        try:
            import os

            if os.path.islink("/etc/localtime"):
                p = os.path.realpath("/etc/localtime")
                return p.split("zoneinfo/", 1)[1]
        except (OSError, IndexError):
            pass
        return "Europe/Paris"

    def tick(self):
        if self.live.isChecked() and self.isVisible():
            self.when.blockSignals(True)
            self.when.setDateTime(QDateTime.currentDateTime())
            self.when.blockSignals(False)
            self.update()

    def update(self):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        q = self.when.dateTime()
        naive = dt.datetime(q.date().year(), q.date().month(), q.date().day(), q.time().hour(), q.time().minute())
        try:
            src = ZoneInfo(self.src.currentData())
        except ZoneInfoNotFoundError:
            return
        if self.live.isChecked():
            ref = dt.datetime.now(dt.timezone.utc)
        else:
            ref = naive.replace(tzinfo=src)
        self.table.setRowCount(0)
        base_off = ref.astimezone(src).utcoffset()
        for name, tz in CITIES:
            try:
                t = ref.astimezone(ZoneInfo(tz))
            except ZoneInfoNotFoundError:
                continue
            r = self.table.rowCount()
            self.table.insertRow(r)
            diff = (t.utcoffset() - base_off).total_seconds() / 3600
            day = (t.date() - ref.astimezone(src).date()).days
            hour = f"{t:%H:%M}" + (tr(" (lendemain)") if day > 0 else tr(" (veille)") if day < 0 else "")
            night = t.hour < 7 or t.hour >= 22
            work = 9 <= t.hour < 18 and t.weekday() < 5
            it = QTableWidgetItem(("🌙 " if night else "💼 " if work else "☀️ ") + hour)
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            self.table.setItem(r, 0, QTableWidgetItem(tr(name)))
            self.table.setItem(r, 1, it)
            self.table.setItem(r, 2, QTableWidgetItem(tr("même heure") if diff == 0 else num(f"{diff:+g}") + " h"))
        self.table.resizeColumnsToContents()


# --------------------------------------------------------------------------- minuteur


@register
class Timers(Tool):
    id = "timer"
    name = "Minuteur, chronomètre et Pomodoro"
    category = CAT
    description = "Compte à rebours avec alerte, chronomètre avec tours, et sessions Pomodoro (25 min de travail / 5 min de pause)."
    keywords = "minuteur chronomètre compte à rebours pomodoro alarme tour timer"

    def create_widget(self):
        return TimerPage(self)


class TimerPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)
        big = QFont()
        big.setPointSize(48)
        big.setBold(True)

        # compte à rebours
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.cd_in = QTimeEdit(QTime(0, 5, 0))
        self.cd_in.setDisplayFormat("HH:mm:ss")
        row.addWidget(QLabel(tr("Durée")))
        row.addWidget(self.cd_in)
        for lab, secs in ((tr("1 min"), 60), (tr("5 min"), 300), (tr("10 min"), 600), (tr("15 min"), 900), (tr("30 min"), 1800), (tr("1 h"), 3600)):
            b = QPushButton(lab)
            b.clicked.connect(lambda _=False, s=secs: self.cd_in.setTime(QTime(0, 0).addSecs(s)))
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        self.cd_lab = QLabel("05:00")
        self.cd_lab.setFont(big)
        self.cd_lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.cd_lab, 1)
        btns = QHBoxLayout()
        self.cd_btn = QPushButton(tr("▶ Démarrer"))
        self.cd_btn.setProperty("primary", True)
        self.cd_btn.clicked.connect(self.cd_toggle)
        reset = QPushButton(tr("Réinitialiser"))
        reset.clicked.connect(self.cd_reset)
        btns.addStretch()
        btns.addWidget(self.cd_btn)
        btns.addWidget(reset)
        btns.addStretch()
        v.addLayout(btns)
        tabs.addTab(w, tr("Compte à rebours"))
        self.cd_end = None
        self.cd_left = 300.0

        # chronomètre
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        self.sw_lab = QLabel("00:00.0")
        self.sw_lab.setFont(big)
        self.sw_lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v2.addWidget(self.sw_lab)
        b2 = QHBoxLayout()
        self.sw_btn = QPushButton(tr("▶ Démarrer"))
        self.sw_btn.setProperty("primary", True)
        self.sw_btn.clicked.connect(self.sw_toggle)
        lap = QPushButton(tr("Tour"))
        lap.clicked.connect(self.sw_lap)
        rs = QPushButton(tr("Réinitialiser"))
        rs.clicked.connect(self.sw_reset)
        b2.addStretch()
        for b in (self.sw_btn, lap, rs):
            b2.addWidget(b)
        b2.addStretch()
        v2.addLayout(b2)
        self.laps = QListWidget()
        v2.addWidget(self.laps, 1)
        tabs.addTab(w2, tr("Chronomètre"))
        self.sw_start = None
        self.sw_acc = 0.0
        self.sw_last = 0.0

        # pomodoro
        w3 = QWidget()
        v3 = QVBoxLayout(w3)
        f = QFormLayout()
        self.p_work, self.p_short, self.p_long = QSpinBox(), QSpinBox(), QSpinBox()
        for s, val in ((self.p_work, 25), (self.p_short, 5), (self.p_long, 15)):
            s.setRange(1, 180)
            s.setValue(val)
            s.setSuffix(" min")
        f.addRow(tr("Travail"), self.p_work)
        f.addRow(tr("Pause courte"), self.p_short)
        f.addRow(tr("Pause longue (toutes les 4 sessions)"), self.p_long)
        v3.addLayout(f)
        self.p_state = QLabel(tr("Prêt"))
        self.p_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.p_state.setStyleSheet("font-size: 18px;")
        v3.addWidget(self.p_state)
        self.p_lab = QLabel("25:00")
        self.p_lab.setFont(big)
        self.p_lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v3.addWidget(self.p_lab, 1)
        b3 = QHBoxLayout()
        self.p_btn = QPushButton(tr("▶ Commencer"))
        self.p_btn.setProperty("primary", True)
        self.p_btn.clicked.connect(self.p_toggle)
        skip = QPushButton(tr("Passer"))
        skip.clicked.connect(self.p_next)
        b3.addStretch()
        b3.addWidget(self.p_btn)
        b3.addWidget(skip)
        b3.addStretch()
        v3.addLayout(b3)
        tabs.addTab(w3, tr("Pomodoro"))
        self.p_phase, self.p_count, self.p_end, self.p_left = "work", 0, None, 25 * 60.0

        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    @staticmethod
    def fmt(secs: float, tenths=False) -> str:
        secs = max(0.0, secs)
        h, rem = divmod(int(secs), 3600)
        m, s = divmod(rem, 60)
        base = f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
        return base + (f".{int(secs * 10) % 10}" if tenths else "")

    def alert(self, title, msg):
        from PySide6.QtWidgets import QApplication

        QApplication.beep()
        QApplication.alert(self.window())
        notify(title, msg)

    # compte à rebours
    def cd_toggle(self):
        if self.cd_end:
            self.cd_left = self.cd_end - time.monotonic()
            self.cd_end = None
            self.cd_btn.setText(tr("▶ Reprendre"))
        else:
            if self.cd_left <= 0 or self.cd_btn.text() == tr("▶ Démarrer"):
                self.cd_left = QTime(0, 0).secsTo(self.cd_in.time())
            if self.cd_left <= 0:
                return
            self.cd_end = time.monotonic() + self.cd_left
            self.cd_btn.setText(tr("⏸ Pause"))

    def cd_reset(self):
        self.cd_end = None
        self.cd_left = QTime(0, 0).secsTo(self.cd_in.time())
        self.cd_btn.setText(tr("▶ Démarrer"))
        self.cd_lab.setText(self.fmt(self.cd_left))

    # chronomètre
    def sw_elapsed(self):
        return self.sw_acc + (time.monotonic() - self.sw_start if self.sw_start else 0)

    def sw_toggle(self):
        if self.sw_start:
            self.sw_acc = self.sw_elapsed()
            self.sw_start = None
            self.sw_btn.setText(tr("▶ Reprendre"))
        else:
            self.sw_start = time.monotonic()
            self.sw_btn.setText(tr("⏸ Pause"))

    def sw_lap(self):
        t = self.sw_elapsed()
        if t:
            self.laps.insertItem(0, tr("Tour {count} : {fmt}   (total {fmt_t})", count=self.laps.count() + 1, fmt=self.fmt(t - self.sw_last, True), fmt_t=self.fmt(t, True)))
            self.sw_last = t

    def sw_reset(self):
        self.sw_start, self.sw_acc, self.sw_last = None, 0.0, 0.0
        self.laps.clear()
        self.sw_btn.setText(tr("▶ Démarrer"))
        self.sw_lab.setText("00:00.0")

    # pomodoro
    def p_duration(self):
        return {"work": self.p_work, "short": self.p_short, "long": self.p_long}[self.p_phase].value() * 60

    def p_toggle(self):
        if self.p_end:
            self.p_left = self.p_end - time.monotonic()
            self.p_end = None
            self.p_btn.setText(tr("▶ Reprendre"))
        else:
            if self.p_state.text() == tr("Prêt"):
                self.p_left = self.p_duration()
            self.p_end = time.monotonic() + self.p_left
            self.p_btn.setText(tr("⏸ Pause"))
            self.p_label()

    def p_label(self):
        self.p_state.setText({"work": tr("🍅 Travail — session {p_count}", p_count=self.p_count + 1), "short": tr("☕ Pause courte"),
                              "long": tr("🌿 Pause longue")}[self.p_phase])

    def p_next(self):
        if self.p_phase == "work":
            self.p_count += 1
            self.p_phase = "long" if self.p_count % 4 == 0 else "short"
        else:
            self.p_phase = "work"
        self.p_left = self.p_duration()
        if self.p_end:
            self.p_end = time.monotonic() + self.p_left
        self.p_label()
        self.p_lab.setText(self.fmt(self.p_left))

    def tick(self):
        now = time.monotonic()
        if self.cd_end:
            left = self.cd_end - now
            self.cd_lab.setText(self.fmt(left + 0.999))
            if left <= 0:
                self.cd_end, self.cd_left = None, 0
                self.cd_btn.setText(tr("▶ Démarrer"))
                self.cd_lab.setText("00:00")
                self.alert(tr("Minuteur terminé"), tr("Le compte à rebours est écoulé."))
        if self.sw_start:
            self.sw_lab.setText(self.fmt(self.sw_elapsed(), True))
        if self.p_end:
            left = self.p_end - now
            self.p_lab.setText(self.fmt(left + 0.999))
            if left <= 0:
                was = self.p_phase
                self.p_next()
                self.alert("Pomodoro", tr("Au travail !") if was != "work" else tr("C'est l'heure de la pause."))


# --------------------------------------------------------------------------- bloc-notes


@register
class Notes(Tool):
    id = "notes"
    name = "Bloc-notes"
    category = CAT
    description = "Plusieurs notes rapides enregistrées automatiquement, retrouvées à chaque ouverture de l'application."
    keywords = "notes bloc-notes mémo brouillon pense-bête texte sauvegarde"

    def create_widget(self):
        return NotesPage(self)


class NotesPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.s = QSettings()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row = QHBoxLayout()
        self.list = QListWidget()
        self.list.setMaximumWidth(240)
        side = QVBoxLayout()
        side.addWidget(self.list, 1)
        b = QHBoxLayout()
        add = QPushButton(tr("＋ Nouvelle"))
        add.clicked.connect(self.new)
        rm = QPushButton(tr("Supprimer"))
        rm.clicked.connect(self.delete)
        b.addWidget(add)
        b.addWidget(rm)
        side.addLayout(b)
        row.addLayout(side)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText(tr("Écrivez ici… La première ligne sert de titre. Tout est enregistré automatiquement."))
        row.addWidget(self.edit, 1)
        lay.addLayout(row, 1)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        lay.addWidget(self.status)
        raw = self.s.value("notes/all", "[]", type=str)
        import json

        try:
            self.notes = json.loads(raw) or [""]
        except ValueError:
            self.notes = [""]
        if not isinstance(self.notes, list) or not all(isinstance(n, str) for n in self.notes):
            self.notes = [""]
        self.save_timer = QTimer(self, singleShot=True, interval=600)
        self.save_timer.timeout.connect(self.save)
        from PySide6.QtWidgets import QApplication

        # fermeture juste après une frappe : l'enregistrement différé est fait tout de suite
        QApplication.instance().aboutToQuit.connect(lambda: self.save_timer.isActive() and self.save())
        self.refresh_list()
        self.list.currentRowChanged.connect(self.show_note)
        self.edit.textChanged.connect(self.changed)
        self.list.setCurrentRow(0)

    def title(self, t: str) -> str:
        first = t.strip().splitlines()[0] if t.strip() else tr("Note vide")
        return first[:40]

    def refresh_list(self):
        cur = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        for n in self.notes:
            self.list.addItem(self.title(n))
        self.list.setCurrentRow(max(0, min(cur, len(self.notes) - 1)))
        self.list.blockSignals(False)

    def show_note(self, i):
        if 0 <= i < len(self.notes):
            self.edit.blockSignals(True)
            self.edit.setPlainText(self.notes[i])
            self.edit.blockSignals(False)
            self.status.setText(tr("{len} mot(s)", len=len(self.notes[i].split())))

    def changed(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.notes):
            self.notes[i] = self.edit.toPlainText()
            self.list.item(i).setText(self.title(self.notes[i]))
            self.save_timer.start()

    def save(self):
        import json

        self.s.setValue("notes/all", json.dumps(self.notes, ensure_ascii=False))
        self.status.setText(tr("Enregistré à {now:%H:%M:%S} • {len} mot(s)", now=dt.datetime.now(), len=len(self.edit.toPlainText().split())))

    def new(self):
        self.notes.insert(0, "")
        self.refresh_list()
        self.list.setCurrentRow(0)
        self.show_note(0)
        self.edit.setFocus()
        self.save()

    def delete(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.notes):
            from PySide6.QtWidgets import QMessageBox

            if self.notes[i].strip() and QMessageBox.question(self, tr("Supprimer"), tr("Supprimer cette note ?")) != \
                    QMessageBox.StandardButton.Yes:
                return
            del self.notes[i]
            if not self.notes:
                self.notes = [""]
            self.refresh_list()
            self.show_note(self.list.currentRow())
            self.save()


# --------------------------------------------------------------------------- ratio d'image


@register
class AspectRatio(Tool):
    id = "aspect-ratio"
    name = "Calculateur de ratio et de résolution"
    category = CAT
    description = "Calcule le format (16:9, 4:3…) d'une taille, la dimension manquante pour garder les proportions, et la densité (PPP) d'un écran."
    keywords = "ratio proportions 16:9 résolution redimensionner largeur hauteur ppp dpi écran pouces"

    def create_widget(self):
        return RatioPage(self)


class RatioPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Taille d'origine"))
        f = QFormLayout()
        self.w, self.h = QSpinBox(), QSpinBox()
        for s, v in ((self.w, 1920), (self.h, 1080)):
            s.setRange(1, 1_000_000)
            s.setValue(v)
            s.setSuffix(" px")
        f.addRow(tr("Largeur"), self.w)
        f.addRow(tr("Hauteur"), self.h)
        self.nw = QSpinBox()
        self.nw.setRange(0, 1_000_000)
        self.nw.setValue(1280)
        self.nw.setSuffix(" px")
        f.addRow(tr("Nouvelle largeur"), self.nw)
        self.inch = spin(0, 500, 27, 1, tr(" pouces"), 0.5)
        f.addRow(tr("Diagonale de l'écran"), self.inch)
        bl.addLayout(f)
        lay.addWidget(box)
        self.res = result_label()
        lay.addWidget(self.res)
        lay.addStretch()
        for s in (self.w, self.h, self.nw, self.inch):
            s.valueChanged.connect(self.update)
        self.update()

    def update(self):
        W, H = self.w.value(), self.h.value()
        g = math.gcd(W, H)
        rw, rh = W // g, H // g
        named = {(16, 9): "16:9", (4, 3): "4:3", (3, 2): "3:2", (1, 1): "1:1", (21, 9): "21:9", (16, 10): "16:10",
                 (9, 16): "9:16", (5, 4): "5:4", (4, 5): "4:5", (64, 27): "≈ 21:9", (43, 18): "≈ 21:9"}
        approx = min(named, key=lambda k: abs(k[0] / k[1] - W / H))
        lines = [tr("Ratio exact : <b>{rw}:{rh}</b> ({ratio})", rw=rw, rh=rh, ratio=num(f"{W / H:.4f}")) +
                 (tr(" — proche de {named}", named=named[approx]) if (rw, rh) != approx else ""),
                 tr("Mégapixels : {mpx} Mpx", mpx=num(f"{W * H / 1e6:.2f}"))]
        if self.nw.value():
            lines.append(tr("Pour une largeur de {value} px → hauteur <b>{round} px</b>", value=self.nw.value(), round=round(self.nw.value() * H / W)))
        if self.inch.value():
            ppi = math.hypot(W, H) / self.inch.value()
            wi = self.inch.value() * W / math.hypot(W, H) * 2.54
            hi = self.inch.value() * H / math.hypot(W, H) * 2.54
            lines.append(tr("Densité : <b>{ppi} PPP</b> — dalle d'environ {wi} × {hi} cm", ppi=f"{ppi:.0f}",
                               wi=num(f"{wi:.1f}"), hi=num(f"{hi:.1f}")))
        self.res.setText("<br>".join(lines))


__all__ = ["Opt", "QLineEdit", "ToolError"]
