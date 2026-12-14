"""Outils documents (v1.6) : facture électronique Factur-X, comparer deux documents, tableur en PDF imprimable,
page web enregistrée en PDF ou EPUB."""
from __future__ import annotations

import datetime as dt
import difflib
import email
import email.policy
import html
import json
import re
import tempfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from PySide6.QtCore import QDate, QSettings
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ...core import (
    BatchTool, Opt, RunPanel, Tool, ToolError, error, existing_file, header, make_output_dir, out_path, panel, safe_name,
    unique_path,
)
from .. import register
from ...i18n import tr

CAT = "Documents"


# --------------------------------------------------------------------------- Factur-X


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_number(s: str) -> Decimal:
    s = (s or "").strip().replace(" ", "").replace(" ", "").replace(",", ".").replace("€", "")
    if not s:
        return Decimal(0)
    try:
        return Decimal(s)
    except Exception:  # noqa: BLE001
        raise ToolError(f"nombre invalide : « {s} »")


UNITS = {"unité": "C62", "u": "C62", "forfait": "C62", "heure": "HUR", "h": "HUR", "jour": "DAY", "j": "DAY",
         "mois": "MON", "kg": "KGM", "m": "MTR", "m²": "MTK", "l": "LTR", "km": "KMT"}
EXEMPT_REASON = "TVA non applicable, art. 293 B du CGI"
DOC_TYPES = {"invoice": ("380", "Facture"), "credit": ("381", "Avoir"), "deposit": ("386", "Facture d'acompte")}


def facturx_totals(lines: list[dict]) -> dict:
    """Totaux par taux de TVA, arrondis ligne par ligne puis par taux (règles EN 16931)."""
    by_rate: dict[Decimal, Decimal] = {}
    for ln in lines:
        ln["total"] = money(ln["qty"] * ln["price"])
        by_rate[ln["rate"]] = by_rate.get(ln["rate"], Decimal(0)) + ln["total"]
    breakdown = [(rate, base, money(base * rate / 100)) for rate, base in sorted(by_rate.items(), reverse=True)]
    net = sum((ln["total"] for ln in lines), Decimal(0))
    tax = sum((t for _, _, t in breakdown), Decimal(0))
    return {"net": net, "tax": tax, "gross": net + tax, "breakdown": breakdown}


def facturx_data(d: dict) -> dict:
    """Dictionnaire EN 16931 (termes BT-xx) attendu par la bibliothèque factur-x."""
    t = facturx_totals(d["lines"])

    def party(p: dict) -> dict:
        out = {"name": p["name"], "addr_l1": p["address"], "postcode": p["postcode"], "city": p["city"],
               "country_code": p.get("country") or "FR"}
        siret = re.sub(r"\D", "", p.get("siret", ""))
        if siret:
            out["identifiers"] = {"0009": siret}
            out["legal_identifier"] = siret[:9]
            out["legal_identifier_schemeid"] = "0002"
        if p.get("vat"):
            out["vat_identifier"] = p["vat"].replace(" ", "").upper()
        if p.get("email"):
            out["contacts"] = [{"email": p["email"]}]
        return out

    data = {
        "BT-1": d["number"], "BT-2": d["date"], "BT-3": DOC_TYPES[d["kind"]][0], "BT-5": "EUR",
        "BG-4": party(d["seller"]), "BG-7": party(d["buyer"]),
        "BG-1": [
            {"BT-21": "PMT", "BT-22": "Indemnité forfaitaire pour frais de recouvrement en cas de retard de paiement : "
                                      "40 €."},
            {"BT-21": "PMD", "BT-22": "En cas de retard de paiement, des pénalités sont exigibles au taux de trois "
                                      "fois le taux d'intérêt légal."},
            {"BT-21": "AAB", "BT-22": "Pas d'escompte pour paiement anticipé."},
        ],
        "BG-23": [], "BG-25": [],
        "BT-106": str(t["net"]), "BT-109": str(t["net"]), "BT-110": str(t["tax"]), "BT-112": str(t["gross"]),
        "BT-115": str(t["gross"]),
    }
    # date de la vente ou de la prestation (mention obligatoire ; bloc « livraison » exigé par le schéma)
    data["BT-72"] = d.get("delivery") or d["date"]
    if d.get("due"):
        data["BT-9"] = d["due"]
    if d.get("terms"):
        data["BT-20"] = d["terms"]
    if d.get("order"):
        data["BT-13"] = d["order"]
    if d["seller"].get("legal"):
        data["BG-4"]["legal_info"] = d["seller"]["legal"]
    if d.get("iban"):
        data["BT-81"] = "30"  # virement
        data["BT-84"] = d["iban"].replace(" ", "").upper()
        if d.get("bic"):
            data["BT-86"] = d["bic"].replace(" ", "").upper()
    for rate, base, tax in t["breakdown"]:
        row = {"BT-116": str(base), "BT-117": str(tax), "BT-118": "S" if rate else "E", "BT-119": str(rate)}
        if not rate:
            row["BT-120"] = EXEMPT_REASON
            row["BT-121"] = "VATEX-FR-FRANCHISE"
        data["BG-23"].append(row)
    for i, ln in enumerate(d["lines"], 1):
        data["BG-25"].append({
            "BT-126": str(i), "BT-153": ln["name"], "BT-129": str(ln["qty"]), "BT-130": ln["unit"],
            "BT-146": str(ln["price"]), "BT-131": str(ln["total"]), "BT-151": "S" if ln["rate"] else "E",
            "BT-152": str(ln["rate"]),
        })
    return data


def validate_invoice(d: dict) -> str | None:
    s, b = d["seller"], d["buyer"]
    for who, p in (("vous", s), ("le client", b)):
        for k, lab in (("name", "le nom"), ("address", "l'adresse"), ("postcode", "le code postal"), ("city", "la ville")):
            if not p.get(k, "").strip():
                return f"Indiquez {lab} ({who})."
    siret = re.sub(r"\D", "", s.get("siret", ""))
    if len(siret) != 14:
        return "Votre SIRET doit compter 14 chiffres (obligatoire sur une facture)."
    from stdnum.fr import siret as stdsiret

    if not stdsiret.is_valid(siret):
        return "Votre SIRET n'est pas valide (clé de contrôle incorrecte)."
    bs = re.sub(r"\D", "", b.get("siret", ""))
    if bs and (len(bs) != 14 or not stdsiret.is_valid(bs)):
        return "Le SIRET du client n'est pas valide."
    if not d["number"].strip():
        return "Indiquez le numéro de la facture."
    if not d["lines"]:
        return "Ajoutez au moins une ligne."
    if any(ln["rate"] for ln in d["lines"]) and not s.get("vat"):
        return "Avec de la TVA, votre numéro de TVA intracommunautaire est obligatoire."
    if d.get("iban"):
        from stdnum import iban

        if not iban.is_valid(d["iban"]):
            return "L'IBAN n'est pas valide."
    return None


def invoice_html(d: dict) -> str:
    t = facturx_totals(d["lines"])
    e = html.escape

    def eur(x) -> str:
        return f"{x:,.2f}".replace(",", " ").replace(".", ",") + " €"

    def num(x) -> str:
        s = f"{x:f}".rstrip("0").rstrip(".") if "." in f"{x:f}" else f"{x}"
        return s.replace(".", ",")

    def party(p, title):
        lines = [f"<b>{e(p['name'])}</b>", e(p["address"]), e(f"{p['postcode']} {p['city']}")]
        if (p.get("country") or "FR") != "FR":
            lines.append(e(p["country"]))
        if p.get("siret"):
            lines.append(f"SIRET : {e(p['siret'])}")
        if p.get("vat"):
            lines.append(f"N° TVA : {e(p['vat'])}")
        if p.get("email"):
            lines.append(e(p["email"]))
        return f"<td width='50%' valign='top'><p style='color:#666;font-size:8pt'>{title}</p>{'<br>'.join(lines)}</td>"

    rows = "".join(
        f"<tr><td>{e(ln['name'])}</td><td align='right'>{num(ln['qty'])} {e(ln['unit_label'])}</td>"
        f"<td align='right'>{eur(ln['price'])}</td><td align='right'>{num(ln['rate'])} %</td>"
        f"<td align='right'>{eur(ln['total'])}</td></tr>" for ln in d["lines"])
    vat_rows = "".join(f"<tr><td>TVA {num(r)} % sur {eur(b)}</td><td align='right'>{eur(x)}</td></tr>"
                       for r, b, x in t["breakdown"] if r)
    kind = DOC_TYPES[d["kind"]][1]
    mentions = []
    if not any(ln["rate"] for ln in d["lines"]):
        mentions.append(EXEMPT_REASON + ".")
    if d.get("terms"):
        mentions.append(f"Conditions de paiement : {e(d['terms'])}.")
    mentions += ["Pénalités de retard : trois fois le taux d'intérêt légal. Indemnité forfaitaire pour frais de "
                 "recouvrement : 40 €. Pas d'escompte pour paiement anticipé."]
    if d.get("iban"):
        mentions.append(f"Paiement par virement — IBAN : {e(d['iban'])}" + (f" — BIC : {e(d['bic'])}" if d.get("bic") else ""))
    if d["seller"].get("legal"):
        mentions.append(e(d["seller"]["legal"]))
    return f"""<html><body style="font-family:'Segoe UI','Noto Sans',sans-serif;font-size:10pt">
<table width='100%'><tr>{party(d['seller'], 'ÉMETTEUR')}{party(d['buyer'], 'CLIENT')}</tr></table>
<h1 style='font-size:18pt;margin-top:18pt'>{kind} n° {e(d['number'])}</h1>
<p>Date : {d['date']:%d/%m/%Y} — date de la prestation : {(d.get('delivery') or d['date']):%d/%m/%Y}
{f" — échéance : {d['due']:%d/%m/%Y}" if d.get('due') else ''}
{f" — commande : {e(d['order'])}" if d.get('order') else ''}</p>
<table width='100%' cellspacing='0' cellpadding='5' border='1' style='border-collapse:collapse;border-color:#bbb'>
<tr style='background:#f0f0f0'><th align='left'>Désignation</th><th align='right'>Quantité</th>
<th align='right'>Prix unitaire HT</th><th align='right'>TVA</th><th align='right'>Total HT</th></tr>{rows}</table>
<table width='45%' align='right' cellpadding='4' style='margin-top:10pt'>
<tr><td>Total HT</td><td align='right'>{eur(t['net'])}</td></tr>{vat_rows}
<tr><td><b>Total TTC</b></td><td align='right'><b>{eur(t['gross'])}</b></td></tr>
<tr><td><b>Net à payer</b></td><td align='right'><b>{eur(t['gross'])}</b></td></tr></table>
<p style='clear:both;margin-top:40pt;font-size:8pt;color:#555'>{'<br>'.join(mentions)}</p>
<p style='font-size:7pt;color:#888'>Facture électronique Factur-X (profil EN 16931) : les données structurées sont
incluses dans ce PDF.</p></body></html>"""


def make_facturx(d: dict, dest: Path, visual_pdf: Path | None = None) -> Path:
    """Facture Factur-X : PDF/A-3 lisible par un humain + XML CII EN 16931 intégré, vérifié par le schéma officiel."""
    import logging

    from facturx import generate_from_binary, generate_xml

    logging.getLogger("factur-x").setLevel(logging.ERROR)
    try:
        xml = generate_xml(facturx_data(d), flavor="factur-x", level="en16931", check_xsd=True,
                           check_schematron=False)
    except Exception as e:  # noqa: BLE001
        raise ToolError(f"données de facture refusées par le format Factur-X : {e}")
    if visual_pdf is None:
        from .creation import html_to_pdf

        with tempfile.TemporaryDirectory(prefix="otb-fx-") as tmp:
            visual = html_to_pdf(invoice_html(d), Path(tmp) / "facture.pdf", 15, title=f"Facture {d['number']}")
            pdf = visual.read_bytes()
    else:
        pdf = visual_pdf.read_bytes()
    meta = {"author": d["seller"]["name"], "keywords": "Factur-X, facture", "title": f"{DOC_TYPES[d['kind']][1]} "
            f"{d['number']}", "subject": f"{DOC_TYPES[d['kind']][1]} {d['number']} du {d['date']:%d/%m/%Y}"}
    try:
        out = generate_from_binary(pdf, xml, flavor="factur-x", level="en16931", check_xsd=True,
                                   pdf_metadata=meta, lang="fr-FR")
    except Exception as e:  # noqa: BLE001
        raise ToolError(f"création du PDF Factur-X impossible : {e}")
    dest.write_bytes(out)
    return dest


@register
class FacturX(Tool):
    id = "facturx"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Facture électronique Factur-X"
    category = CAT
    description = ("Crée une facture conforme à la facturation électronique (Factur-X, profil EN 16931) : PDF "
                   "lisible + données structurées intégrées, vérifiées par le schéma officiel.")
    keywords = ("factur-x facturx facture électronique e-invoicing réforme 2026 pdp chorus pro en16931 cii pdf/a-3 "
                "dématérialisée b2b")

    def create_widget(self):
        return FacturXPage(self)


class FacturXPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.s = QSettings()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        top = QHBoxLayout()
        self.seller = self._party("Vous (émetteur)", "facturx/seller", legal=True)
        self.buyer = self._party("Client", None, legal=False)
        top.addWidget(self.seller["box"])
        top.addWidget(self.buyer["box"])
        lay.addLayout(top)
        box, bl = panel("Document")
        g = QGridLayout()
        self.kind = QComboBox()
        for k, (_, lab) in DOC_TYPES.items():
            self.kind.addItem(lab, k)
        self.number = QLineEdit(self.s.value("facturx/next", f"{dt.date.today():%Y}-001", type=str))
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.due = QDateEdit(QDate.currentDate().addDays(30))
        self.due.setCalendarPopup(True)
        self.terms = QLineEdit("30 jours")
        self.order = QLineEdit()
        self.order.setPlaceholderText("facultatif")
        self.iban = QLineEdit(self.s.value("facturx/iban", "", type=str))
        self.bic = QLineEdit(self.s.value("facturx/bic", "", type=str))
        self.bic.setPlaceholderText("facultatif")
        for i, (lab, w) in enumerate((("Type", self.kind), ("Numéro", self.number), ("Date", self.date),
                                      ("Échéance", self.due), ("Conditions", self.terms), ("N° de commande", self.order),
                                      ("IBAN", self.iban), ("BIC", self.bic))):
            g.addWidget(QLabel(lab), i // 4, (i % 4) * 2)
            g.addWidget(w, i // 4, (i % 4) * 2 + 1)
        bl.addLayout(g)
        lay.addWidget(box)
        self.table = QTableWidget(2, 5)
        self.table.setHorizontalHeaderLabels(["Désignation", "Quantité", "Unité", "Prix unitaire HT", "TVA %"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, hh.ResizeMode.Stretch)
        self.table.setMinimumHeight(150)
        for r in range(2):
            self._init_row(r)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        add = QPushButton("＋ Ligne")
        add.clicked.connect(self._add_row)
        rm = QPushButton("− Ligne")
        rm.clicked.connect(lambda: self.table.removeRow(self.table.currentRow() if self.table.currentRow() >= 0
                                                        else self.table.rowCount() - 1))
        self.franchise = QCheckBox("Franchise en base de TVA (micro-entreprise)")
        self.franchise.setChecked(self.s.value("facturx/franchise", False, type=bool))
        self.pdf_in = QLineEdit()
        self.pdf_in.setPlaceholderText("facultatif : votre propre PDF de facture")
        pick = QPushButton("Choisir…")
        pick.clicked.connect(self._pick_pdf)
        self.total = QLabel()
        self.total.setStyleSheet("font-weight:600")
        for w in (add, rm, self.franchise):
            row.addWidget(w)
        row.addStretch()
        row.addWidget(self.total)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Visuel :"))
        row2.addWidget(self.pdf_in, 1)
        row2.addWidget(pick)
        lay.addLayout(row2)
        self.panel = RunPanel("Créer la facture Factur-X", show_log=True)
        self.panel.run_btn.clicked.connect(self.run)
        lay.addWidget(self.panel)
        self.table.itemChanged.connect(self._update_total)
        self.franchise.toggled.connect(self._update_total)

    def _party(self, title, key, legal):
        box, bl = panel(title)
        f = QFormLayout()
        saved = {}
        if key:
            try:
                saved = json.loads(self.s.value(key, "{}", type=str) or "{}")
            except ValueError:
                saved = {}
            if not isinstance(saved, dict):
                saved = {}
        fields = {}
        spec = [("name", "Nom / raison sociale"), ("address", "Adresse"), ("postcode", "Code postal"), ("city", "Ville"),
                ("country", "Pays (code)"), ("siret", "SIRET"), ("vat", "N° TVA intracom."), ("email", "E-mail")]
        if legal:
            spec.append(("legal", "Mentions légales"))
        for k, lab in spec:
            w = QLineEdit(str(saved.get(k, "FR" if k == "country" else "")))
            if k == "legal":
                w.setPlaceholderText("ex. EI — Dispensé d'immatriculation")
            if k in ("vat", "email", "siret") and not legal:
                w.setPlaceholderText("facultatif")
            f.addRow(lab, w)
            fields[k] = w
        bl.addLayout(f)
        return {"box": box, "fields": fields, "key": key}

    def _init_row(self, r):
        unit = QComboBox()
        unit.setEditable(False)
        for lab in ("unité", "forfait", "heure", "jour", "mois", "kg", "m", "m²", "l", "km"):
            unit.addItem(lab, UNITS[lab])
        self.table.setCellWidget(r, 2, unit)
        self.table.setItem(r, 1, QTableWidgetItem("1"))
        self.table.setItem(r, 4, QTableWidgetItem("20"))

    def _add_row(self):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self._init_row(r)

    def _pick_pdf(self):
        p, _ = QFileDialog.getOpenFileName(self, "PDF de la facture", "", "PDF (*.pdf)")
        if p:
            self.pdf_in.setText(p)

    def lines(self) -> list[dict]:
        out = []
        for r in range(self.table.rowCount()):
            def cell(c):
                it = self.table.item(r, c)  # noqa: B023 (appelée dans la même itération)
                return it.text().strip() if it else ""
            name = cell(0)
            if not name:
                continue
            unit = self.table.cellWidget(r, 2)
            out.append({"name": name, "qty": parse_number(cell(1) or "1"), "price": parse_number(cell(3)),
                        "rate": Decimal(0) if self.franchise.isChecked() else parse_number(cell(4)),
                        "unit": unit.currentData() if unit else "C62", "unit_label": unit.currentText() if unit else ""})
        return out

    def _update_total(self, *_):
        try:
            t = facturx_totals(self.lines())
            self.total.setText(f"HT {t['net']:.2f} € · TVA {t['tax']:.2f} € · TTC {t['gross']:.2f} €".replace(".", ","))
        except ToolError:
            self.total.setText("")

    def data(self) -> dict:
        def party(p):
            return {k: w.text().strip() for k, w in p["fields"].items()}

        qd = self.date.date()
        qdue = self.due.date()
        return {"seller": party(self.seller), "buyer": party(self.buyer), "kind": self.kind.currentData(),
                "number": self.number.text().strip(), "date": dt.date(qd.year(), qd.month(), qd.day()),
                "due": dt.date(qdue.year(), qdue.month(), qdue.day()), "terms": self.terms.text().strip(),
                "order": self.order.text().strip(), "iban": self.iban.text().strip(), "bic": self.bic.text().strip(),
                "lines": self.lines()}

    def run(self):
        try:
            d = self.data()
        except ToolError as e:
            error(self, str(e))
            return
        msg = validate_invoice(d)
        if msg:
            error(self, msg)
            return
        self.s.setValue("facturx/seller", json.dumps(d["seller"], ensure_ascii=False))
        self.s.setValue("facturx/iban", d["iban"])
        self.s.setValue("facturx/bic", d["bic"])
        self.s.setValue("facturx/franchise", self.franchise.isChecked())
        visual = existing_file(self.pdf_in.text()) if self.pdf_in.text().strip() else None
        if self.pdf_in.text().strip() and visual is None:
            error(self, "Le PDF choisi est introuvable.")
            return
        out = make_output_dir(self.tool.name)
        number = d["number"]

        def work(job):
            dest = unique_path(out / f"{safe_name(DOC_TYPES[d['kind']][1] + ' ' + number)}.pdf")
            make_facturx(d, dest, visual)
            t = facturx_totals(d["lines"])
            job.log(f"✔ Factur-X EN 16931 : {len(d['lines'])} ligne(s), total TTC {t['gross']} €. XML vérifié par le "
                    "schéma officiel.")
            return [dest]

        def done(_):
            m = re.match(r"^(.*?)(\d+)$", number)
            if m:
                self.number.setText(f"{m.group(1)}{int(m.group(2)) + 1:0{len(m.group(2))}d}")
                self.s.setValue("facturx/next", self.number.text())

        self.panel.start(work, out, on_done=done)


# --------------------------------------------------------------------------- comparer deux documents


DOC_EXT = ("docx", "odt", "doc", "rtf", "txt", "md", "pdf", "html", "htm")


def document_text(job, path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".pdf":
        from ..pdf.essentiels import open_pdf

        return "\n\n".join((pg.extract_text() or "") for pg in open_pdf(path).pages)
    if ext in (".txt", ".md"):
        from ..fichiers.dossiers import read_text_any

        return read_text_any(path)[0]
    from .creation import DocumentsToText

    text = DocumentsToText.native(path)
    if text is not None:
        return text
    from .conversion import soffice_convert

    with tempfile.TemporaryDirectory(prefix="otb-cmp-") as tmp:
        f = soffice_convert(job, path, "txt:Text (encoded):UTF8", Path(tmp))
        return f.read_text(encoding="utf-8-sig", errors="replace")


def _paragraphs(text: str) -> list[str]:
    """Une ligne non vide = un paragraphe (Word et OpenDocument séparent leurs paragraphes par un saut de ligne)."""
    return [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.replace("\r", "").splitlines() if ln.strip()]


def diff_words(a: str, b: str) -> str:
    """Paragraphe modifié : mots supprimés barrés en rouge, ajoutés soulignés en vert."""
    wa, wb = re.findall(r"\S+|\s+", a), re.findall(r"\S+|\s+", b)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(html.escape("".join(wa[i1:i2])))
            continue
        if i2 > i1:
            out.append(f"<span style='color:#b71c1c;background:#ffebee;text-decoration:line-through'>"
                       f"{html.escape(''.join(wa[i1:i2]))}</span>")
        if j2 > j1:
            out.append(f"<span style='color:#1b5e20;background:#e8f5e9;text-decoration:underline'>"
                       f"{html.escape(''.join(wb[j1:j2]))}</span>")
    return "".join(out)


def compare_report(name_a: str, name_b: str, pa: list[str], pb: list[str]) -> tuple[str, dict]:
    sm = difflib.SequenceMatcher(None, pa, pb, autojunk=False)
    blocks, stats = [], {"added": 0, "removed": 0, "changed": 0}
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            n = i2 - i1
            if n > 2:
                blocks.append(f"<p style='color:#999;font-size:8pt'>… {n} paragraphe(s) identique(s) …</p>")
            else:
                blocks += [f"<p style='color:#777'>{html.escape(p)}</p>" for p in pa[i1:i2]]
            continue
        if op == "replace":
            pairs = list(zip(pa[i1:i2], pb[j1:j2]))
            for x, y in pairs:
                if difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() < 0.45:
                    # phrase réécrite : l'ancienne barrée puis la nouvelle (le mot à mot serait illisible)
                    blocks.append(f"<p style='border-left:3px solid #c62828;padding-left:6px;color:#b71c1c;"
                                  f"text-decoration:line-through'>{html.escape(x)}</p>")
                    blocks.append(f"<p style='border-left:3px solid #2e7d32;padding-left:6px;color:#1b5e20'>"
                                  f"{html.escape(y)}</p>")
                    stats["removed"] += 1
                    stats["added"] += 1
                    continue
                blocks.append(f"<p style='border-left:3px solid #f9a825;padding-left:6px'>{diff_words(x, y)}</p>")
                stats["changed"] += 1
            for x in pa[i1 + len(pairs):i2]:
                blocks.append(f"<p style='border-left:3px solid #c62828;padding-left:6px;color:#b71c1c;"
                              f"text-decoration:line-through'>{html.escape(x)}</p>")
                stats["removed"] += 1
            for y in pb[j1 + len(pairs):j2]:
                blocks.append(f"<p style='border-left:3px solid #2e7d32;padding-left:6px;color:#1b5e20'>"
                              f"{html.escape(y)}</p>")
                stats["added"] += 1
        elif op == "delete":
            for x in pa[i1:i2]:
                blocks.append(f"<p style='border-left:3px solid #c62828;padding-left:6px;color:#b71c1c;"
                              f"text-decoration:line-through'>{html.escape(x)}</p>")
                stats["removed"] += 1
        else:
            for y in pb[j1:j2]:
                blocks.append(f"<p style='border-left:3px solid #2e7d32;padding-left:6px;color:#1b5e20'>"
                              f"{html.escape(y)}</p>")
                stats["added"] += 1
    ratio = round(sm.ratio() * 100)
    head = (f"<h2>{tr('Comparaison de documents')}</h2><p><b>{tr('Avant')}</b> : {html.escape(name_a)}<br>"
            f"<b>{tr('Après')}</b> : {html.escape(name_b)}<br>"
            + tr("Le {now:%d/%m/%Y à %H:%M} · similarité {ratio} %", now=dt.datetime.now(), ratio=ratio) + "</p><p>"
            + tr("{changed} paragraphe(s) modifié(s), {added} ajouté(s), {removed} supprimé(s).",
                 changed=stats["changed"], added=stats["added"], removed=stats["removed"])
            + "</p><p style='font-size:8pt'><span style='color:#b71c1c;text-decoration:line-through'>"
            + tr("texte supprimé") + "</span> · <span style='color:#1b5e20;text-decoration:underline'>"
            + tr("texte ajouté") + "</span></p><hr>")
    body = "".join(blocks) if any(stats.values()) else tr("<p><b>Aucune différence de texte.</b></p>")
    return (f"<html><body style=\"font-family:'Segoe UI','Noto Sans',sans-serif;font-size:10pt\">{head}{body}"
            "</body></html>"), stats


@register
class CompareDocuments(BatchTool):
    id = "doc-compare"
    name = "Comparer deux documents"
    category = CAT
    description = ("Compare deux versions d'un document (Word, OpenDocument, PDF, texte) et produit un rapport : "
                   "passages ajoutés, supprimés et modifiés mot à mot.")
    keywords = "comparer différences versions word docx contrat révision modifications suivi diff avant après"
    extensions = DOC_EXT
    combine = True
    min_files = 2
    drop_text = "Déposez l'ancienne version puis la nouvelle"
    options = [Opt("fmt", "Rapport", "choice", "pdf", [("pdf", "PDF"), ("html", "Page web (HTML)")])]

    def needs_install(self, paths, opts):
        return ["libreoffice"] if any(p.suffix.lower() in (".doc", ".odt", ".rtf") for p in paths) else []

    def process_all(self, job, paths, o, out):
        if len(paths) != 2:
            raise ToolError(tr("comparez exactement deux fichiers : l'ancienne version, puis la nouvelle."))
        a, b = paths
        job.fraction(0.1)
        ta, tb = document_text(job, a), document_text(job, b)
        if not ta.strip() and not tb.strip():
            raise ToolError(tr("aucun texte trouvé (documents scannés ? passez-les d'abord à l'OCR)."))
        job.fraction(0.5)
        report, st = compare_report(a.name, b.name, _paragraphs(ta), _paragraphs(tb))
        dest = unique_path(out / tr("Comparaison - {stem}.{ext}", stem=safe_name(a.stem)[:60], ext=o["fmt"]))
        if o["fmt"] == "html":
            dest.write_text(report, encoding="utf-8")
        else:
            from .creation import html_to_pdf

            html_to_pdf(report, dest, 15, title=tr("Comparaison de documents"))
        job.log(tr("{changed} modifié(s), {added} ajouté(s), {removed} supprimé(s).", changed=st['changed'], added=st['added'], removed=st['removed']))
        return dest


# --------------------------------------------------------------------------- tableur en PDF imprimable


def sheet_tables(path: Path, sheets: str) -> list[tuple[str, list[list]]]:
    from .office_natif import _trim, csv_rows

    if path.suffix.lower() in (".csv", ".tsv"):
        rows = _trim(csv_rows(path))
        return [(path.stem, rows)] if rows else []  # CSV vide : « aucune feuille non vide »
    import openpyxl

    wanted = {s.strip().casefold() for s in sheets.split(",") if s.strip()}
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = []
    try:
        for ws in wb.worksheets:
            if getattr(ws, "sheet_state", "visible") != "visible":
                continue
            if wanted and ws.title.casefold() not in wanted:
                continue
            rows = _trim([list(r) for _, r in zip(range(50000), ws.iter_rows(values_only=True))])
            if rows:
                out.append((ws.title, rows))
    finally:
        wb.close()
    return out


def render_tables_pdf(job, tables, dest: Path, orientation: str, grid: bool, title: bool, font_pt: float) -> dict:
    """Chaque feuille ajustée à la largeur de la page (réduite si besoin), ligne d'en-tête répétée."""
    from PySide6.QtCore import QMarginsF, QRectF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument

    from .office_natif import _fmt

    w = QPdfWriter(str(dest))
    w.setResolution(300)
    w.setCreator("OpenToolbox")
    p = None
    info = {"pages": 0, "min_scale": 1.0}
    border = "1" if grid else "0"
    for k, (name, rows) in enumerate(tables):
        job.check()
        job.fraction(k / len(tables))
        cols = max(len(r) for r in rows)
        land = orientation == "landscape" or (orientation == "auto" and cols > 7)
        w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape if land
                                    else QPageLayout.Orientation.Portrait, QMarginsF(10, 10, 10, 10),
                                    QPageLayout.Unit.Millimeter))
        if p is None:
            p = QPainter(w)
        elif k:
            w.newPage()
        page = w.pageLayout().paintRectPixels(w.resolution())
        head = "".join(f"<th>{html.escape(_fmt(v))}</th>" for v in rows[0])
        body = "".join("<tr>" + "".join(
            f"<td{' align=right' if isinstance(v, (int, float)) and not isinstance(v, bool) else ''}>"
            f"{html.escape(_fmt(v))}</td>" for v in r) + "</tr>" for r in rows[1:])
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultStyleSheet(f"body {{ font-family: 'Segoe UI','Noto Sans',sans-serif; font-size: {font_pt}pt; }}"
                                 "th { background-color: #eeeeee; font-weight: 600; } td, th { padding: 2px 4px; }")
        cap = f"<p style='font-size:{font_pt + 3}pt;font-weight:600'>{html.escape(name)}</p>" if title else ""
        doc.setHtml(f"<body>{cap}<table border='{border}' cellspacing='0' cellpadding='2' "
                    f"style='border-collapse:collapse;border-color:#999'><thead><tr>{head}</tr></thead>{body}"
                    "</table></body>")
        # largeur naturelle du tableau (en points à 72 ppp), puis réduction pour tenir dans la page
        doc.setTextWidth(-1)
        natural = doc.idealWidth()
        pts_per_px = 72 / w.resolution()
        page_w_pt = page.width() * pts_per_px
        scale = min(1.0, page_w_pt / max(natural, 1))
        info["min_scale"] = min(info["min_scale"], scale)
        doc_w = page_w_pt / scale
        doc_h = page.height() * pts_per_px / scale
        doc.setTextWidth(doc_w)
        doc.setPageSize(QSizeF(doc_w, doc_h))
        n = doc.pageCount()
        for i in range(n):
            if i:
                w.newPage()
            p.save()
            f = scale / pts_per_px
            p.scale(f, f)
            p.translate(0, -i * doc_h)
            doc.drawContents(p, QRectF(0, i * doc_h, doc_w, doc_h))
            p.restore()
        info["pages"] += n
    if p is not None:
        p.end()
    return info


@register
class SheetToPdf(BatchTool):
    id = "sheet-to-pdf"
    name = "Tableur en PDF imprimable"
    category = CAT
    description = ("Transforme un classeur Excel ou un CSV en PDF bien imprimé : chaque feuille tient dans la "
                   "largeur de la page, la ligne d'en-tête est répétée, l'orientation est choisie seule.")
    keywords = "excel xlsx csv tableur imprimer pdf ajuster largeur page paysage feuille tableau impression"
    extensions = ("xlsx", "xlsm", "csv", "tsv", "ods", "xls")
    options = [
        Opt("orient", "Orientation", "choice", "auto", [("auto", "Automatique (paysage si beaucoup de colonnes)"),
                                                        ("portrait", "Portrait"), ("landscape", "Paysage")]),
        Opt("sheets", "Feuilles", "str", "", placeholder="toutes", help="Noms séparés par des virgules."),
        Opt("grid", "Quadrillage", "bool", True),
        Opt("title", "Nom de la feuille en titre", "bool", True),
        Opt("size", "Taille du texte", "float", 9, minimum=5, maximum=16, step=0.5, suffix=" pt"),
    ]

    def needs_install(self, paths, opts):
        return ["libreoffice"] if any(p.suffix.lower() in (".ods", ".xls") for p in paths) else []

    def process(self, job, path, o, out):
        src = path
        with tempfile.TemporaryDirectory(prefix="otb-sheet-") as tmp:
            if path.suffix.lower() in (".ods", ".xls"):
                from .conversion import soffice_convert

                src = soffice_convert(job, path, "xlsx", Path(tmp))
            tables = sheet_tables(src, o["sheets"])
            if not tables:
                raise ToolError(tr("aucune feuille non vide") + (tr(" portant ces noms.") if o["sheets"].strip() else "."))
            dest = out_path(out, path, ".pdf")
            info = render_tables_pdf(job, tables, dest, o["orient"], o["grid"], o["title"], o["size"])
        note = tr(", texte réduit à {min_scale:.0f} %", min_scale=info['min_scale'] * 100) if info["min_scale"] < 0.999 else ""
        job.log(tr("{name} : {len_tables} feuille(s), {pages} page(s){note}.", name=path.name, len_tables=len(tables), pages=info['pages'], note=note))
        if info["min_scale"] < 0.5:
            job.log(tr("⚠ tableau très large : le texte est petit. Essayez l'orientation paysage ou moins de colonnes."))
        return dest


# --------------------------------------------------------------------------- page web enregistrée


def mhtml_to_folder(path: Path, folder: Path) -> Path:
    """Décompose une page .mhtml / .mht (« Page web, fichier unique ») en page HTML + ressources locales."""
    msg = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    parts = [p for p in msg.walk() if not p.is_multipart()]
    if not parts:
        raise ToolError(tr("fichier MHTML vide ou illisible."))
    main = next((p for p in parts if p.get_content_type() == "text/html"), None)
    if main is None:
        raise ToolError(tr("aucune page HTML dans ce fichier MHTML."))
    mapping: dict[str, str] = {}
    for i, p in enumerate(parts):
        if p is main:
            continue
        loc = p.get("Content-Location") or ""
        cid = (p.get("Content-ID") or "").strip("<>")
        ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp",
               "image/svg+xml": ".svg", "text/css": ".css"}.get(p.get_content_type(), "")
        if not ext:
            continue
        name = f"res{i}{ext}"
        try:
            (folder / name).write_bytes(p.get_payload(decode=True) or b"")
        except OSError:
            continue
        if loc:
            mapping[loc] = name
        if cid:
            mapping[f"cid:{cid}"] = name
    raw = main.get_payload(decode=True) or b""
    text = raw.decode(main.get_content_charset() or "utf-8", "replace")
    for k in sorted(mapping, key=len, reverse=True):
        text = text.replace(k, mapping[k])
    page = folder / "page.html"
    page.write_text(text, encoding="utf-8")
    return page


def main_content(text: str, keep_all: bool) -> tuple[str, str]:
    """(titre, HTML allégé) : scripts, menus, bandeaux et formulaires retirés ; l'article principal si trouvé."""
    from lxml import html as lh

    try:
        tree = lh.fromstring(text)
    except Exception:  # noqa: BLE001
        raise ToolError(tr("page HTML illisible."))
    title = (tree.findtext(".//title") or "").strip()
    for bad in tree.xpath("//script|//style|//noscript|//iframe|//form|//button|//svg|//link|//meta|//input"):
        bad.drop_tree()
    if not keep_all:
        for bad in tree.xpath("//nav|//header|//footer|//aside|//*[@role='navigation' or @role='banner' or "
                              "@role='contentinfo' or @aria-hidden='true']"):
            bad.drop_tree()
        for cand in ("//article", "//main", "//*[@role='main']"):
            found = tree.xpath(cand)
            if found:
                best = max(found, key=lambda e: len(e.text_content()))
                if len(best.text_content().strip()) > 200:
                    return title, lh.tostring(best, encoding="unicode")
    body = tree.find(".//body")
    return title, lh.tostring(body if body is not None else tree, encoding="unicode")


@register
class WebPageToDocument(BatchTool):
    id = "web-to-pdf"
    name = "Page web enregistrée en PDF ou EPUB"
    category = CAT
    description = ("Transforme une page web enregistrée (HTML ou MHTML « fichier unique ») en PDF ou en livre EPUB "
                   "propre, sans menus ni publicités, pour la lire ou l'archiver.")
    keywords = "page web html mhtml mht enregistrer article archiver lire plus tard pdf epub navigateur"
    extensions = ("html", "htm", "mhtml", "mht")
    options = [
        Opt("fmt", "Format", "choice", "pdf", [("pdf", "PDF"), ("epub", "Livre EPUB")]),
        Opt("all", "Garder toute la page (menus, bandeaux…)", "bool", False,
            help="Par défaut, seul l'article principal est gardé."),
    ]

    def process(self, job, path, o, out):
        from ..fichiers.dossiers import read_text_any

        with tempfile.TemporaryDirectory(prefix="otb-web-") as tmp:
            folder = Path(tmp)
            if path.suffix.lower() in (".mhtml", ".mht"):
                page = mhtml_to_folder(path, folder)
                base = folder
            else:
                page, base = path, path.parent
            title, body = main_content(read_text_any(page)[0], o["all"])
            title = title or path.stem
            doc = (f"<html><head><title>{html.escape(title)}</title></head><body><h1>{html.escape(title)}</h1>"
                   f"{body}</body></html>")
            if o["fmt"] == "pdf":
                from .creation import html_to_pdf

                dest = out_path(out, path, ".pdf")
                html_to_pdf(doc, dest, 18, base=base, title=title)
            else:
                import shutil

                from .epub import MakeEpub

                if base != folder:  # images de la page (dossier « _files » des navigateurs) : à côté de l'article
                    for f in base.iterdir():
                        if f.is_dir() and f.name.endswith(("_files", "_fichiers")):
                            shutil.copytree(f, folder / f.name, dirs_exist_ok=True)
                art = folder / "article.html"
                art.write_text(doc, encoding="utf-8")
                opts = {"title": title, "author": "", "lang": "fr", "cover": "", "split": False}
                made = MakeEpub().process_all(job, [art], opts, folder)
                dest = out_path(out, path, ".epub")
                shutil.move(str(made[0] if isinstance(made, list) else made), dest)
        job.log(f"{path.name} → « {title[:70]} »")
        return dest


# --------------------------------------------------------------------------- résumer (IA)

SUMMARY_EXT = ("txt", "md", "pdf", "docx", "odt", "doc", "rtf", "html", "htm", "epub", "srt", "vtt", "pptx")
CHUNK_TOKENS = 2500


def _llm(key: str):
    import ctranslate2
    import tokenizers

    from ...ai_models import require
    from ..ai import THREADS, cached

    m = require(key)
    return cached(("qwen", key), lambda: (
        ctranslate2.Generator(str(m.path()), device="cpu", compute_type="int8", intra_threads=THREADS),
        tokenizers.Tokenizer.from_file(m.file("tokenizer.json"))), family="llm")


def chat(job, key: str, system: str, user: str, max_new: int = 700) -> str:
    """Réponse du modèle (décodage glouton, annulable jeton par jeton)."""
    gen, tok = _llm(key)
    # un document ne doit pas pouvoir fermer le message et écrire des consignes à la place de l'application
    user = re.sub(r"<\|(im_start|im_end|endoftext)\|>", "", user)
    prompt = (f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n"
              "<|im_start|>assistant\n")
    ids = []
    for step in gen.generate_tokens(tok.encode(prompt, add_special_tokens=False).tokens, max_length=max_new,
                                    sampling_topk=1, repetition_penalty=1.08,
                                    end_token=["<|im_end|>", "<|endoftext|>"]):
        job.check()
        ids.append(step.token_id)
    text = tok.decode(ids).strip()
    if len(ids) >= max_new - 1:  # coupé par la limite : on s'arrête à la dernière phrase ou ligne complète
        cut = max(text.rfind("\n"), text.rfind(". "), text.rfind(".\n"))
        if cut > len(text) // 2:
            text = text[:cut + 1].rstrip()
    # préambule de politesse (« Voici le résumé… : ») retiré
    return re.sub(r"^(voici|ci-dessous)[^\n]{0,80}:\s*\n+", "", text, flags=re.IGNORECASE).strip()


def text_chunks(text: str, tok, size: int = CHUNK_TOKENS) -> list[str]:
    paras = [p for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    chunks, cur, n = [], [], 0
    for p in paras:
        k = len(tok.encode(p, add_special_tokens=False).ids)
        if cur and n + k > size:
            chunks.append("\n".join(cur))
            cur, n = [], 0
        cur.append(p[: size * 4])  # paragraphe démesuré : tronqué plutôt que de déborder du contexte
        n += min(k, size)
    if cur:
        chunks.append("\n".join(cur))
    return chunks


LENGTHS = {"short": ("en 3 à 5 phrases", 400), "medium": ("en 10 à 15 lignes", 700),
           "long": ("de façon détaillée, en une page environ", 1200)}


@register
class Summarize(BatchTool):
    id = "ai-summarize"
    name = "Résumer un document (IA)"
    category = CAT
    description = ("Résume un document, un PDF, un compte rendu ou une transcription, en paragraphes ou en points "
                   "clés, sur votre ordinateur (modèle Qwen2.5, hors ligne).")
    keywords = "résumer résumé synthèse points clés ia llm document pdf compte rendu réunion transcription tl;dr"
    extensions = SUMMARY_EXT
    options = [
        Opt("model", "Modèle", "choice", "qwen-0.5b", [("qwen-0.5b", "Rapide (inclus)"),
                                                       ("qwen-1.5b", "Précis (à télécharger, ≈ 1,5 Go)")]),
        Opt("length", "Longueur", "choice", "medium", [("short", "Court"), ("medium", "Moyen"), ("long", "Détaillé")]),
        Opt("style", "Forme", "choice", "bullets", [("bullets", "Points clés"), ("prose", "Paragraphes")]),
        Opt("lang", "Langue du résumé", "choice", "français", [("français", "Français"), ("anglais", "Anglais")]),
    ]

    def needs_install(self, paths, o):
        keys = [o["model"]]
        if any(p.suffix.lower() in (".doc", ".odt", ".rtf") for p in paths):
            keys.append("libreoffice")
        return keys

    def process(self, job, path, o, out):
        text = document_text(job, path)
        if path.suffix.lower() in (".srt", ".vtt"):
            text = "\n".join(ln for ln in text.splitlines()
                             if ln.strip() and "-->" not in ln and not ln.strip().isdecimal() and ln.strip() != "WEBVTT")
        text = re.sub(r"[ \t]+", " ", text).strip()
        if len(text.split()) < 40:
            raise ToolError(tr("texte trop court pour être résumé (document scanné ? passez-le d'abord à l'OCR)."))
        _, tok = _llm(o["model"])
        chunks = text_chunks(text, tok)
        how, max_new = LENGTHS[o["length"]]
        # consignes du modèle : en français, langue de sortie choisie par l'option « lang »  (i18n: source)
        form = ("sous forme de points clés (une ligne par point, commençant par « - »)" if o["style"] == "bullets"
                else "en paragraphes rédigés, sans titres, sans listes ni puces")
        system = (f"Tu résumes fidèlement des documents en {o['lang']}. Tu n'inventes rien, tu gardes les chiffres, dates, noms et décisions importants.")
        job.log(tr("{name} : {len} mots, {len_chunks} partie(s) à lire…", name=path.name, len=len(text.split()), len_chunks=len(chunks)))
        if len(chunks) == 1:
            summary = chat(job, o["model"], system, f"Résume ce texte {how}, {form} :\n\n{chunks[0]}", max_new)
        else:
            notes = []
            for i, c in enumerate(chunks):
                job.fraction(i / (len(chunks) + 1))
                notes.append(chat(job, o["model"], system, f"Note les informations essentielles de cet extrait, en points courts :\n\n{c}", 350))
                job.log(tr("  partie {i}/{len_chunks} lue", i=i + 1, len_chunks=len(chunks)))
            joined = "\n".join(notes)
            summary = chat(job, o["model"], system, f"Voici des notes prises sur les parties successives d'un document. Rédige le résumé de l'ensemble {how}, {form} :\n\n{joined}", max_new)
        dest = out_path(out, path, ".md", tr(" (résumé)"))
        dest.write_text(tr("# Résumé — {stem}", stem=path.stem) + f"\n\n{summary}\n\n---\n*"
                        + tr("Résumé automatique (IA hors ligne, {model}) : à vérifier sur le document d'origine.",
                             model=o["model"]) + "*\n", encoding="utf-8")
        return dest
