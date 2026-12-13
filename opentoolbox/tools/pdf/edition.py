"""Outils PDF (v1.6) : insérer un PDF, en-têtes et pieds de page, annoter, vérifier une signature, PDF/A,
scanner de documents (photos → PDF propre)."""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import math
import re
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject

from ...core import BatchTool, Opt, ToolError, out_path, safe_name, unique_path
from .. import register
from .essentiels import PAGES_HELP, apply_overlay, open_pdf, parse_ranges
from ...i18n import N_, tr

CAT = "PDF"


# --------------------------------------------------------------------------- insérer un PDF


@register
class PdfInsert(BatchTool):
    id = "pdf-insert"
    name = "Insérer un PDF dans un autre"
    category = CAT
    description = ("Insère un ou plusieurs PDF (annexe, page de garde, page oubliée…) à l'endroit voulu d'un "
                   "document : le premier fichier de la liste est le document principal.")
    keywords = "insérer intercaler ajouter page annexe position milieu"
    extensions = ("pdf",)
    combine = True
    min_files = 2
    options = [
        Opt("after", "Insérer après la page", "int", 1, minimum=0, maximum=100000,
            help="0 = au tout début ; un nombre plus grand que le nombre de pages = à la fin."),
        Opt("name", "Nom du fichier", "str", "", placeholder="nom du document principal"),
    ]

    def process_all(self, job, paths, o, out):
        base = open_pdf(paths[0])
        n = len(base.pages)
        at = min(o["after"], n)
        w = PdfWriter()
        for i in range(at):
            w.add_page(base.pages[i])
        added = 0
        for k, p in enumerate(paths[1:]):
            job.check()
            job.fraction(k / len(paths))
            for page in open_pdf(p).pages:
                w.add_page(page)
                added += 1
        for i in range(at, n):
            w.add_page(base.pages[i])
        name = safe_name(o["name"].strip()) if o["name"].strip() else tr("{stem} (complété)", stem=paths[0].stem)
        dest = unique_path(out / f"{name}.pdf")
        w.write(str(dest))
        where = tr("au début") if at == 0 else tr("à la fin") if at == n else tr("après la page {at}", at=at)
        job.log(tr("{added} page(s) insérée(s) {where} : {len_pages} pages au total.", added=added, where=where, len_pages=len(w.pages)))
        return dest


# --------------------------------------------------------------------------- en-têtes et pieds de page


def fill_fields(text: str, page: int, total: int, file: str) -> str:
    return (text.replace("{page}", str(page)).replace("{total}", str(total))
            .replace("{date}", dt.date.today().strftime("%d/%m/%Y")).replace("{fichier}", file))


@register
class PdfHeaderFooter(BatchTool):
    id = "pdf-header-footer"
    name = "En-têtes et pieds de page"
    category = CAT
    description = ("Ajoute un en-tête et un pied de page (gauche, centre, droite) : texte libre, numéro de page, "
                   "date, nom du fichier.")
    keywords = "entête en-tête pied de page bas de page référence confidentiel date numéro"
    extensions = ("pdf",)
    _help = "Champs : {page}, {total}, {date}, {fichier}."
    options = [
        Opt("hl", "En-tête à gauche", "str", "", help=_help),
        Opt("hc", "En-tête au centre", "str", "", help=_help),
        Opt("hr", "En-tête à droite", "str", "{date}", help=_help),
        Opt("fl", "Pied de page à gauche", "str", "{fichier}", help=_help),
        Opt("fc", "Pied de page au centre", "str", "", help=_help),
        Opt("fr", "Pied de page à droite", "str", "Page {page} / {total}", help=_help),
        Opt("size", "Taille du texte", "int", 9, minimum=5, maximum=36, suffix=" pt"),
        Opt("margin", "Marge", "int", 10, minimum=2, maximum=60, suffix=" mm"),
        Opt("line", "Filet de séparation", "bool", False),
        Opt("pages", "Pages", "str", "", placeholder="toutes", help=PAGES_HELP),
    ]

    def validate(self, o):
        if not any(o[k].strip() for k in ("hl", "hc", "hr", "fl", "fc", "fr")):
            return tr("Saisissez au moins un texte d'en-tête ou de pied de page.")
        return None

    def process(self, job, path, o, out):
        from PySide6.QtCore import QLineF, QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QPen

        total = len(open_pdf(path).pages)
        sel = set(parse_ranges(o["pages"], total))
        m = o["margin"] / 25.4 * 72
        A = Qt.AlignmentFlag

        def draw(p, i, w, h):
            f = QFont("Helvetica")
            f.setStyleHint(QFont.StyleHint.SansSerif)
            f.setPointSizeF(o["size"])
            p.setFont(f)
            p.setPen(QColor(70, 70, 70))
            box = o["size"] * 1.8
            for row, y in (("h", m - box / 2 + o["size"] / 2), ("f", h - m - o["size"] / 2 - box / 2)):
                rect = QRectF(m, y, w - 2 * m, box)
                for col, al in (("l", A.AlignLeft), ("c", A.AlignHCenter), ("r", A.AlignRight)):
                    t = o[row + col].strip()
                    if t:
                        p.drawText(rect, al | A.AlignVCenter, fill_fields(t, i + 1, total, path.stem))
                if o["line"] and any(o[row + c].strip() for c in "lcr"):
                    p.setPen(QPen(QColor(150, 150, 150), 0.5))
                    ly = rect.bottom() + 1 if row == "h" else rect.top() - 1
                    p.drawLine(QLineF(m, ly, w - m, ly))
                    p.setPen(QColor(70, 70, 70))

        return apply_overlay(job, path, out_path(out, path, tag=tr(" (en-têtes)")), draw, sel)


# --------------------------------------------------------------------------- annoter


# valeur = texte apposé (traduit au moment d'apposer), libellé = choix affiché
STAMPS = [("PAYÉ", "PAYÉ"), ("COPIE", "COPIE"), (N_("REÇU LE {date}"), "REÇU LE <date>"), ("BROUILLON", "BROUILLON"),
          ("VALIDÉ", "VALIDÉ"), ("ANNULÉ", "ANNULÉ"), ("CONFIDENTIEL", "CONFIDENTIEL"), ("custom", "Texte libre…")]


def find_text_rects(path: Path, terms: list[str], whole_words: bool) -> dict[int, list[list[tuple]]]:
    """{page: [rectangles par occurrence]} des termes cherchés (coordonnées PDF, origine en bas à gauche)."""
    import pypdfium2 as pdfium

    from .contenu import merge_line_rects, page_text

    rx = re.compile("|".join((r"\b" + re.escape(t) + r"\b") if whole_words else re.escape(t) for t in terms),
                    re.IGNORECASE)
    hits: dict[int, list[list[tuple]]] = {}
    doc = pdfium.PdfDocument(str(path))
    try:
        for i in range(len(doc)):
            tp = doc[i].get_textpage()
            text, _ = page_text(tp)
            for mt in rx.finditer(text):
                rects = merge_line_rects([tp.get_rect(k) for k in
                                          range(tp.count_rects(mt.start(), mt.end() - mt.start()))])
                if rects:
                    hits.setdefault(i, []).append(rects)
            tp.close()
    finally:
        doc.close()
    return hits


@register
class PdfAnnotate(BatchTool):
    id = "pdf-annotate"
    name = "Annoter un PDF"
    category = CAT
    description = ("Surligne des mots ou expressions, ajoute une note repliable ou appose un tampon (PAYÉ, COPIE, "
                   "REÇU LE…), comme sur papier.")
    keywords = "annoter annotation surligner surligneur tampon payé copie reçu note commentaire post-it"
    extensions = ("pdf",)
    options = [
        Opt("mode", "Action", "choice", "highlight", [("highlight", "Surligner des mots"), ("stamp", "Apposer un tampon"),
                                                      ("note", "Ajouter une note")]),
        Opt("terms", "Mots à surligner", "str", "", placeholder="total, échéance, IBAN",
            help="Séparés par des virgules ; les majuscules et minuscules sont ignorées.",
            visible_if=("mode", ("highlight",))),
        Opt("whole", "Mots entiers seulement", "bool", True, visible_if=("mode", ("highlight",))),
        Opt("hcolor", "Couleur du surligneur", "choice", "#ffeb3b",
            [("#ffeb3b", "Jaune"), ("#a5d6a7", "Vert"), ("#90caf9", "Bleu"), ("#f48fb1", "Rose")],
            visible_if=("mode", ("highlight",))),
        Opt("stamp", "Tampon", "choice", "PAYÉ", STAMPS, visible_if=("mode", ("stamp",))),
        Opt("stamp_text", "Texte du tampon", "str", "", visible_if=("stamp", ("custom",))),
        Opt("scolor", "Couleur du tampon", "choice", "#c62828",
            [("#c62828", "Rouge"), ("#1565c0", "Bleu"), ("#2e7d32", "Vert"), ("#424242", "Noir")],
            visible_if=("mode", ("stamp",))),
        Opt("spos", "Position du tampon", "choice", "tr", [("tr", "En haut à droite"), ("c", "Au centre"),
                                                           ("br", "En bas à droite"), ("tl", "En haut à gauche")],
            visible_if=("mode", ("stamp",))),
        Opt("note", "Texte de la note", "str", "", visible_if=("mode", ("note",))),
        Opt("author", "Auteur de la note", "str", "", visible_if=("mode", ("note",))),
        Opt("pages", "Pages", "str", "1", placeholder="toutes", help=PAGES_HELP, visible_if=("mode", ("stamp", "note"))),
    ]

    def validate(self, o):
        if o["mode"] == "highlight" and not [t for t in o["terms"].split(",") if t.strip()]:
            return tr("Indiquez les mots à surligner.")
        if o["mode"] == "stamp" and o["stamp"] == "custom" and not o["stamp_text"].strip():
            return tr("Saisissez le texte du tampon.")
        if o["mode"] == "note" and not o["note"].strip():
            return tr("Saisissez le texte de la note.")
        return None

    def process(self, job, path, o, out):
        if o["mode"] == "stamp":
            return self._stamp(job, path, o, out)
        from PySide6.QtGui import QColor
        from pypdf.annotations import Highlight, Text

        r = open_pdf(path)
        w = PdfWriter(clone_from=r)
        added = 0
        if o["mode"] == "highlight":
            terms = [t.strip() for t in o["terms"].split(",") if t.strip()]
            hits = find_text_rects(path, terms, o["whole"])
            if not hits:
                if not any((pg.extract_text() or "").strip() for pg in r.pages[:5]):
                    raise ToolError(tr("ce PDF ne contient pas de texte (document scanné ?) : passez-le d'abord dans "
                                    "« Rendre un PDF consultable (OCR) »."))
                job.log(tr("{name} : aucun des mots cherchés n'a été trouvé.", name=path.name))
                return None
            c = QColor(o["hcolor"])
            color = f"{c.red():02x}{c.green():02x}{c.blue():02x}"
            for i, occurrences in sorted(hits.items()):
                for rects in occurrences:
                    quads = ArrayObject()
                    for left, bottom, right, top in rects:
                        quads += [_num(v) for v in (left, top, right, top, left, bottom, right, bottom)]
                    box = (min(x[0] for x in rects), min(x[1] for x in rects), max(x[2] for x in rects),
                           max(x[3] for x in rects))
                    w.add_annotation(i, Highlight(rect=box, quad_points=quads, highlight_color=color))
                    added += 1
            job.log(tr("{name} : {added} passage(s) surligné(s) sur {len_hits} page(s).", name=path.name, added=added, len_hits=len(hits)))
            dest = out_path(out, path, tag=tr(" (surligné)"))
        else:
            sel = parse_ranges(o["pages"], len(r.pages))
            for i in sel:
                pg = w.pages[i]
                x1, y1 = float(pg.cropbox.right), float(pg.cropbox.top)
                annot = Text(rect=(x1 - 50, y1 - 50, x1 - 30, y1 - 30), text=o["note"].strip(), open=False)
                if o["author"].strip():
                    annot[NameObject("/T")] = _text(o["author"].strip())
                annot[NameObject("/F")] = NumberObject(4)  # imprimable
                w.add_annotation(i, annot)
                added += 1
            job.log(tr("{name} : note ajoutée sur {added} page(s).", name=path.name, added=added))
            dest = out_path(out, path, tag=tr(" (annoté)"))
        w.write(str(dest))
        return dest

    def _stamp(self, job, path, o, out):
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPen

        total = len(open_pdf(path).pages)
        sel = set(parse_ranges(o["pages"], total))
        raw = o["stamp_text"].strip() if o["stamp"] == "custom" else tr(o["stamp"])
        text = raw.replace("{date}", dt.date.today().strftime("%d/%m/%Y"))

        def draw(p, i, w, h):
            f = QFont("Helvetica")
            f.setStyleHint(QFont.StyleHint.SansSerif)
            f.setBold(True)
            f.setPointSizeF(max(14.0, min(w, h) / 22))
            f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
            p.setFont(f)
            fm = QFontMetricsF(f)
            tw, th = fm.horizontalAdvance(text) + f.pointSizeF() * 1.4, fm.height() * 1.6
            margin = min(w, h) * 0.07
            cx = {"tr": w - margin - tw / 2, "br": w - margin - tw / 2, "tl": margin + tw / 2, "c": w / 2}[o["spos"]]
            cy = {"tr": margin + th, "tl": margin + th, "br": h - margin - th, "c": h / 2}[o["spos"]]
            color = QColor(o["scolor"])
            p.translate(cx, cy)
            p.rotate(-12)
            p.setOpacity(0.85)
            p.setPen(QPen(color, max(1.5, f.pointSizeF() / 9)))
            rect = QRectF(-tw / 2, -th / 2, tw, th)
            p.drawRoundedRect(rect, th * 0.18, th * 0.18)
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

        job.log(tr("{name} : tampon « {text} » sur {len_sel} page(s).", name=path.name, text=text, len_sel=len(sel)))
        return apply_overlay(job, path, out_path(out, path, tag=tr(" (tamponné)")), draw, sel)


def _num(v: float):
    from pypdf.generic import FloatObject

    return FloatObject(round(v, 2))


def _text(s: str):
    from pypdf.generic import TextStringObject

    return TextStringObject(s)


# --------------------------------------------------------------------------- vérifier une signature


def _der_length(data: bytes) -> int:
    """Longueur totale d'une structure DER (le champ /Contents est complété par des zéros)."""
    if len(data) < 2:
        raise ValueError(tr("signature vide"))
    first = data[1]
    if first == 0x80:  # longueur indéfinie (BER) : l'analyseur s'arrête de lui-même à la fin de la structure
        return len(data)
    if first < 0x80:
        return 2 + first
    n = first & 0x7F
    return 2 + n + int.from_bytes(data[2:2 + n], "big")


def _name(cert) -> str:
    n = cert.subject.native
    return n.get("common_name") or n.get("organization_name") or cert.subject.human_friendly


def system_roots() -> tuple[list, list]:
    """Certificats de confiance du système : (racines, autorités intermédiaires).

    Windows : magasins « ROOT » (racines) et « CA » (intermédiaires, qui ne sont PAS des ancres de confiance) ;
    Linux et macOS : fichier de certificats racines.
    """
    import ssl
    import warnings

    from cryptography import x509

    warnings.filterwarnings("ignore", module="cryptography")  # quelques vieilles racines Windows mal encodées
    if hasattr(ssl, "enum_certificates"):  # Windows
        found: dict[str, list] = {"ROOT": [], "CA": []}
        for store, out in found.items():
            try:
                for der, enc, _trust in ssl.enum_certificates(store):
                    if enc == "x509_asn":
                        try:
                            out.append(x509.load_der_x509_certificate(der))
                        except ValueError:
                            pass
            except OSError:
                pass
        return found["ROOT"], found["CA"]
    for f in ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/cert.pem"):
        try:
            return x509.load_pem_x509_certificates(Path(f).read_bytes()), []
        except (OSError, ValueError):
            continue
    return [], []


def _is_ca(cert, anchor: bool = False) -> bool:
    """Le certificat a-t-il le droit d'émettre d'autres certificats ? (basicConstraints CA et keyUsage keyCertSign)
    Une racine du magasin système sans extension (vieilles racines v1) est acceptée ; un intermédiaire, jamais."""
    from cryptography import x509

    try:
        if not cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
            return False
    except x509.ExtensionNotFound:
        if not anchor:
            return False
    except Exception:  # noqa: BLE001 — extensions mal encodées
        return False
    try:
        if not cert.extensions.get_extension_for_class(x509.KeyUsage).value.key_cert_sign:
            return False
    except x509.ExtensionNotFound:
        pass
    except Exception:  # noqa: BLE001
        return False
    return True


def _valid_at(cert, when) -> bool:
    try:
        return cert.not_valid_before_utc <= when <= cert.not_valid_after_utc
    except (AttributeError, TypeError):
        return False


def _issued_by(cert, parent) -> bool:
    try:
        cert.verify_directly_issued_by(parent)
        return True
    except Exception:  # noqa: BLE001 — signature invalide, algorithme non pris en charge…
        return False


def _chain_trusted(signer, certs: list, roots: list, intermediates: list = (), when=None) -> bool:
    """Remonte la chaîne jusqu'à une racine de confiance du système.

    Chaque certificat parent doit être une autorité de certification (CA:true, keyCertSign) valide à la date de
    signature : sinon, n'importe quel certificat final (un certificat de site web, par exemple) pourrait « signer »
    une fausse identité. Les certificats de la signature et les intermédiaires du système ne sont jamais des ancres.
    """
    when = when or dt.datetime.now(dt.timezone.utc)
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    pool = list(certs) + list(intermediates)
    cur, chain = signer, [signer]
    for _ in range(10):
        if any(r.subject == cur.issuer and _is_ca(r, anchor=True) and _issued_by(cur, r) for r in roots):
            return True
        parent = next((c for c in pool if c.subject == cur.issuer and all(c != x for x in chain)
                       and _is_ca(c) and _valid_at(c, when) and _issued_by(cur, c)), None)
        if parent is None:
            return False
        chain.append(parent)
        cur = parent
    return False


def _verify_cms(sig_bytes: bytes, signed_data_bytes: bytes) -> dict:
    from asn1crypto import cms
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

    ci = cms.ContentInfo.load(sig_bytes[:_der_length(sig_bytes)])
    sd = ci["content"]
    si = sd["signer_infos"][0]
    algo = si["digest_algorithm"]["algorithm"].native
    certs = [c.chosen for c in sd["certificates"]] if sd["certificates"].native else []
    sid = si["sid"]
    signer_a = None
    for c in certs:
        if sid.name == "issuer_and_serial_number":
            if c.serial_number == sid.chosen["serial_number"].native and c.issuer == sid.chosen["issuer"]:
                signer_a = c
        elif c.key_identifier == sid.chosen.native:
            signer_a = c
    if signer_a is None:
        raise ToolError(tr("certificat du signataire absent de la signature."))
    issuer = signer_a.issuer.native
    res = {"signer": _name(signer_a), "issuer": issuer.get("common_name") or issuer.get("organization_name")
           or signer_a.issuer.human_friendly,
           "not_before": signer_a["tbs_certificate"]["validity"]["not_before"].native,
           "not_after": signer_a["tbs_certificate"]["validity"]["not_after"].native,
           "self_signed": signer_a.self_signed != "no", "algo": algo.upper(), "timestamp": False, "time": None}
    digest = hashlib.new(algo, signed_data_bytes).digest()
    attrs = si["signed_attrs"]
    if attrs.native:
        md = next((a["values"][0].native for a in attrs if a["type"].native == "message_digest"), None)
        st = next((a["values"][0].native for a in attrs if a["type"].native == "signing_time"), None)
        res["time"] = st
        res["digest_ok"] = md == digest
        to_verify = b"\x31" + attrs.dump()[1:]  # les attributs signés sont signés en tant que SET
    else:
        res["digest_ok"] = True
        to_verify = signed_data_bytes
    unsigned = si["unsigned_attrs"]
    if unsigned.native:
        res["timestamp"] = any(a["type"].native == "signature_time_stamp_token" for a in unsigned)
    crt = x509.load_der_x509_certificate(signer_a.dump())
    key = crt.public_key()
    sig = si["signature"].native
    sig_algo = si["signature_algorithm"]
    h = getattr(hashes, algo.upper().replace("-", "_"))()
    try:
        if isinstance(key, rsa.RSAPublicKey):
            if sig_algo.signature_algo == "rsassa_pss":
                params = sig_algo["parameters"]
                key.verify(sig, to_verify, padding.PSS(padding.MGF1(h), params["salt_length"].native), h)
            else:
                key.verify(sig, to_verify, padding.PKCS1v15(), h)
        elif isinstance(key, ec.EllipticCurvePublicKey):
            key.verify(sig, to_verify, ec.ECDSA(h))
        else:
            raise ToolError(tr("type de clé non pris en charge : {__name__}", __name__=type(key).__name__))
        res["sig_ok"] = True
    except ToolError:
        raise
    except Exception:  # noqa: BLE001
        res["sig_ok"] = False
    others = [x509.load_der_x509_certificate(c.dump()) for c in certs if c is not signer_a]
    roots, intermediates = system_roots()
    when = res["time"] if isinstance(res["time"], dt.datetime) else None
    res["trusted"] = _chain_trusted(crt, others, roots, intermediates, when)
    return res


def signature_fields(reader: PdfReader) -> list[tuple[str, dict]]:
    root = reader.trailer["/Root"]
    form = root.get("/AcroForm")
    out: list[tuple[str, dict]] = []

    def walk(fields, prefix=""):
        for f in fields or []:
            f = f.get_object()
            name = prefix + str(f.get("/T", ""))
            if f.get("/FT") == "/Sig" and f.get("/V") is not None:
                out.append((name, f["/V"].get_object()))
            if "/Kids" in f:
                walk(f["/Kids"], name + ".")

    if form is not None:
        walk(form.get_object().get("/Fields"))
    return out


def _fmt_time(t) -> str:
    if isinstance(t, dt.datetime):
        if t.tzinfo:
            t = t.astimezone()
        return t.strftime(tr("%d/%m/%Y à %H:%M"))
    return str(t)


@register
class PdfVerifySignature(BatchTool):
    id = "pdf-verify-signature"
    name = "Vérifier une signature électronique"
    category = CAT
    description = ("Indique qui a signé un PDF, quand, si la signature est mathématiquement valide et si le "
                   "document a été modifié depuis.")
    keywords = "signature électronique vérifier certificat signé valide authenticité docusign yousign intégrité"
    extensions = ("pdf",)
    writes_output = False
    run_label = "Vérifier"

    def process(self, job, path, o, out):
        data = path.read_bytes()
        try:
            reader = PdfReader(io.BytesIO(data))
        except Exception as e:  # noqa: BLE001
            raise ToolError(tr("PDF illisible : {e}", e=e))
        sigs = signature_fields(reader)
        job.log(f"■ {path.name}")
        if not sigs:
            job.log(tr("  Aucune signature électronique dans ce document (une image de signature n'en est pas une)."))
            return []
        for k, (field, v) in enumerate(sigs, 1):
            job.log(tr("  Signature {k}/{len_sigs} ({v})", k=k, len_sigs=len(sigs), v=field or 'sans nom'))
            sub = str(v.get("/SubFilter", ""))
            try:
                br = [int(x) for x in v["/ByteRange"]]
                content = bytes(v["/Contents"])
            except (KeyError, TypeError, ValueError):
                job.log(tr("    ✖ signature incomplète ou illisible."))
                continue
            if sub not in ("/adbe.pkcs7.detached", "/ETSI.CAdES.detached"):
                job.log(tr("    ⚠ format de signature {v} non pris en charge par cette vérification.", v=sub or 'inconnu'))
                continue
            gap_ok = (br[0] == 0 and data[br[1]:br[1] + 1] == b"<" and data[br[2] - 1:br[2]] == b">"
                      and br[2] - br[1] - 2 == 2 * len(content))
            if not gap_ok:
                job.log(tr("    ✖ plage signée anormale : une partie du fichier n'est couverte par aucune signature "
                        "(document possiblement falsifié)."))
                continue
            signed = data[br[0]:br[0] + br[1]] + data[br[2]:br[2] + br[3]]
            try:
                r = _verify_cms(content, signed)
            except ToolError as e:
                job.log(f"    ✖ {e}")
                continue
            except Exception as e:  # noqa: BLE001
                job.log(tr("    ✖ signature illisible : {__name__}: {e}", __name__=type(e).__name__, e=e))
                continue
            whole = br[2] + br[3] == len(data)
            ok = r["sig_ok"] and r["digest_ok"]
            job.log(tr("    Signataire : {signer}", signer=r['signer']) + (f" ({v['/Name']})" if v.get("/Name") else ""))
            job.log(tr("    Émis par : {issuer}", issuer=r['issuer']))
            when = r["time"] or _pdf_date(v.get("/M"))
            if when:
                job.log(tr("    Date de signature : {_fmt_time_when}", _fmt_time_when=_fmt_time(when))
                        + (tr(" (horodatage certifié)") if r["timestamp"] else tr(" (déclarée par l'ordinateur du signataire)")))
            for key, label in (("/Reason", tr("Motif")), ("/Location", tr("Lieu"))):
                if v.get(key):
                    job.log(f"    {label} : {v[key]}")
            job.log(tr("    {v} Intégrité : ", v='✔' if ok else '✖') + (tr("la signature correspond au contenu signé.")
                                                                if ok else tr("SIGNATURE INVALIDE : le contenu signé a "
                                                                           "été altéré ou la signature est corrompue.")))
            if ok:
                job.log(tr("    ✔ Aucune modification après la signature.") if whole else
                        tr("    ⚠ Le document a été complété après cette signature (autre signature, formulaire rempli, "
                        "annotation…) : ce qui a été ajouté ensuite n'est pas couvert par elle."))
            nb, na = r["not_before"], r["not_after"]
            ref = when if isinstance(when, dt.datetime) else dt.datetime.now(dt.timezone.utc)
            if ref.tzinfo is None:
                ref = ref.replace(tzinfo=dt.timezone.utc)
            valid_then = nb <= ref <= na
            job.log(tr("    {v} Certificat valable du {nb:%d/%m/%Y} au {na:%d/%m/%Y}", v='✔' if valid_then else '⚠', nb=nb, na=na)
                    + ("" if valid_then else tr(" : la signature a été faite en dehors de cette période.")))
            if r["self_signed"]:
                job.log(tr("    ⚠ Certificat auto-signé : n'importe qui peut en créer un à ce nom, l'identité n'est pas "
                        "garantie."))
            elif r["trusted"]:
                job.log(tr("    ✔ Autorité de certification reconnue par le système."))
            else:
                job.log(tr("    ℹ Autorité non reconnue par le système : fréquent pour les signatures européennes "
                        "qualifiées (Adobe Reader consulte une liste de confiance dédiée, en ligne)."))
            job.log(tr("    Algorithme : {algo} · format {lstrip}", algo=r['algo'], lstrip=sub.lstrip('/')))
        return []


def _pdf_date(v) -> dt.datetime | None:
    if not v:
        return None
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([Z+\-])?(\d{2})?'?(\d{2})?", str(v))
    if not m:
        return None
    y, mo, d, h, mi, s = (int(x) if x else dflt for x, dflt in zip(m.groups()[:6], (0, 1, 1, 0, 0, 0)))
    tz = None
    if m.group(7) == "Z":
        tz = dt.timezone.utc
    elif m.group(7) in "+-" and m.group(8):
        off = dt.timedelta(hours=int(m.group(8)), minutes=int(m.group(9) or 0))
        tz = dt.timezone(off if m.group(7) == "+" else -off)
    try:
        return dt.datetime(y, mo, d, h, mi, s, tzinfo=tz or dt.timezone.utc)
    except ValueError:
        return None


# --------------------------------------------------------------------------- PDF/A (archivage)


def _fonts_embedded(reader: PdfReader) -> list[str]:
    """Noms des polices non incorporées (interdites en PDF/A)."""
    missing: set[str] = set()

    def check_font(font):
        font = font.get_object()
        if font.get("/Subtype") == "/Type3":
            return
        if font.get("/Subtype") == "/Type0":
            for d in font.get("/DescendantFonts", []):
                check_font(d)
            return
        desc = font.get("/FontDescriptor")
        desc = desc.get_object() if desc is not None else None
        if desc is None or not any(k in desc for k in ("/FontFile", "/FontFile2", "/FontFile3")):
            missing.add(str(font.get("/BaseFont", "?")).lstrip("/"))

    def walk(res, depth=0):
        if res is None or depth > 8:
            return
        res = res.get_object()
        for f in (res.get("/Font") or {}).values():
            check_font(f)
        for x in (res.get("/XObject") or {}).values():
            x = x.get_object()
            if x.get("/Subtype") == "/Form":
                walk(x.get("/Resources"), depth + 1)

    for page in reader.pages:
        walk(page.get("/Resources"))
    return sorted(missing)


XMP = """<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">
   <pdfaid:part>2</pdfaid:part>
   <pdfaid:conformance>B</pdfaid:conformance>
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">
   <dc:format>application/pdf</dc:format>{title}{creator}
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/">
   <xmp:CreateDate>{created}</xmp:CreateDate>
   <xmp:ModifyDate>{modified}</xmp:ModifyDate>
   <xmp:MetadataDate>{modified}</xmp:MetadataDate>
   <xmp:CreatorTool>{tool}</xmp:CreatorTool>
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:pdf="http://ns.adobe.com/pdf/1.3/">
   <pdf:Producer>{producer}</pdf:Producer>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>"""


def _xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def srgb_icc() -> bytes:
    from PIL import ImageCms

    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def make_pdfa(w: PdfWriter, title: str, author: str) -> None:
    """Ajoute à w ce que PDF/A-2b exige au niveau du document : profil de couleur, métadonnées XMP cohérentes,
    pas de JavaScript ni de fichiers joints, annotations imprimables."""
    from pypdf.generic import StreamObject, TextStringObject

    root = w._root_object
    for key in ("/OpenAction", "/AA"):
        if key in root:
            del root[key]
    if "/Names" in root:
        names = root["/Names"].get_object()
        for sub in ("/JavaScript", "/EmbeddedFiles"):
            if sub in names:
                del names[sub]
    if "/AcroForm" in root:
        af = root["/AcroForm"].get_object()
        for k in ("/NeedAppearances", "/XFA"):
            if k in af:
                del af[k]
    for page in w.pages:
        if "/AA" in page:
            del page["/AA"]
        annots = page.get("/Annots")
        if annots is None:
            continue
        keep = ArrayObject()
        for a in annots.get_object():
            ao = a.get_object()
            st = ao.get("/Subtype")
            if st == "/Popup":
                keep.append(a)
                continue
            if st in ("/Movie", "/Sound", "/Screen", "/3D", "/FileAttachment"):
                continue
            if st != "/Link" and "/AP" not in ao:
                continue  # sans apparence, la note ne peut pas être reproduite à l'identique : retirée
            ao[NameObject("/F")] = NumberObject((int(ao.get("/F", 0)) | 4) & ~(1 | 2 | 32))
            if "/A" in ao and ao["/A"].get_object().get("/S") in ("/JavaScript", "/Launch"):
                del ao["/A"]
            keep.append(a)
        page[NameObject("/Annots")] = keep
    # profil de couleur sRGB pour toutes les couleurs « RVB de l'appareil »
    icc = StreamObject()
    icc.set_data(srgb_icc())
    icc[NameObject("/N")] = NumberObject(3)
    intent = DictionaryObject({
        NameObject("/Type"): NameObject("/OutputIntent"), NameObject("/S"): NameObject("/GTS_PDFA1"),
        NameObject("/OutputConditionIdentifier"): TextStringObject("sRGB IEC61966-2.1"),
        NameObject("/Info"): TextStringObject("sRGB IEC61966-2.1"),
        NameObject("/DestOutputProfile"): w._add_object(icc),
    })
    root[NameObject("/OutputIntents")] = ArrayObject([w._add_object(intent)])
    now = dt.datetime.now().astimezone()
    off = now.strftime("%z")
    iso = now.strftime("%Y-%m-%dT%H:%M:%S") + f"{off[:3]}:{off[3:]}"
    pdfdate = now.strftime("D:%Y%m%d%H%M%S") + f"{off[:3]}'{off[3:]}'"
    info = {"/Producer": "OpenToolbox", "/Creator": "OpenToolbox", "/CreationDate": pdfdate, "/ModDate": pdfdate}
    if title:
        info["/Title"] = title
    if author:
        info["/Author"] = author
    w.metadata = None
    w.add_metadata(info)
    xmp = XMP.format(
        title=f"\n   <dc:title><rdf:Alt><rdf:li xml:lang=\"x-default\">{_xml(title)}</rdf:li></rdf:Alt></dc:title>"
        if title else "",
        creator=f"\n   <dc:creator><rdf:Seq><rdf:li>{_xml(author)}</rdf:li></rdf:Seq></dc:creator>" if author else "",
        created=iso, modified=iso, tool="OpenToolbox", producer="OpenToolbox")
    meta = StreamObject()
    meta.set_data(xmp.encode("utf-8"))
    meta[NameObject("/Type")] = NameObject("/Metadata")
    meta[NameObject("/Subtype")] = NameObject("/XML")
    root[NameObject("/Metadata")] = w._add_object(meta)
    if not w._file_identifiers:  # identifiant de fichier obligatoire
        w.generate_file_identifiers()


def rasterized_writer(job, path: Path, dpi: int, lang: str | None) -> PdfWriter:
    """Pages rendues en images (et texte reconnu en option) : la voie sûre quand le PDF d'origine n'est pas
    convertible tel quel (polices non incorporées…)."""
    import pypdfium2 as pdfium
    from PIL import Image  # noqa: F401

    doc = pdfium.PdfDocument(str(path))
    w = PdfWriter()
    try:
        api = None
        if lang:
            from .ocr import embedded, open_api

            if not embedded():
                raise ToolError(tr("moteur OCR indisponible."))
            api = open_api(job, lang)
        import tempfile

        with tempfile.TemporaryDirectory(prefix="otb-pdfa-") as tmp:
            for i in range(len(doc)):
                job.check()
                job.fraction(i / len(doc) * 0.9)
                pw, ph = doc[i].get_size()
                im = doc[i].render(scale=dpi / 72, may_draw_forms=True).to_pil().convert("RGB")
                if api:
                    jpg = Path(tmp) / f"p{i}.jpg"
                    im.save(jpg, quality=85, dpi=(dpi, dpi))
                    api.SetVariable("tessedit_create_pdf", "1")
                    api.SetVariable("user_defined_dpi", str(dpi))
                    base = Path(tmp) / f"p{i}"
                    if not api.ProcessPages(str(base), str(jpg)):
                        raise ToolError(tr("échec de la reconnaissance sur la page {i}.", i=i + 1))
                    page = PdfReader(str(base) + ".pdf").pages[0]
                else:
                    buf = io.BytesIO()
                    im.save(buf, "PDF", resolution=dpi, quality=85)
                    page = PdfReader(buf).pages[0]
                w.add_page(page).scale_to(pw, ph)  # transformée une fois dans le document (pypdf 7)
        if api:
            api.End()
    finally:
        doc.close()
    return w


@register
class PdfToPdfA(BatchTool):
    id = "pdf-a"
    name = "Convertir en PDF/A (archivage)"
    category = CAT
    description = ("Convertit un PDF au format d'archivage PDF/A-2b, demandé par les administrations, tribunaux et "
                   "plateformes de dépôt : polices incluses, couleurs définies, rien d'actif.")
    keywords = "pdf/a pdfa archivage archive iso 19005 administration dépôt tribunal légal conforme long terme"
    extensions = ("pdf",)
    options = [
        Opt("mode", "Méthode", "choice", "auto",
            [("auto", "Garder le texte si possible (recommandé)"), ("image", "Toujours passer les pages en images")],
            help="Si des polices ne sont pas incluses dans le PDF, les pages sont rendues en images (avec le texte "
                 "reconnu par OCR pour rester consultables)."),
        Opt("ocr", "Garder le texte consultable quand les pages passent en images (OCR)", "bool", True),
        Opt("title", "Titre", "str", "", placeholder="nom du fichier"),
        Opt("author", "Auteur", "str", ""),
    ]

    def process(self, job, path, o, out):
        r = open_pdf(path)
        if r.is_encrypted:
            raise ToolError(tr("PDF protégé : retirez d'abord le mot de passe (le PDF/A interdit le chiffrement)."))
        missing = _fonts_embedded(r) if o["mode"] == "auto" else []
        raster = o["mode"] == "image" or bool(missing)
        if missing:
            job.log(tr("{name} : polices non incluses ({join}{v}) → pages rendues en images", name=path.name, join=', '.join(missing[:4]), v='…' if len(missing) > 4 else '') + (tr(" avec OCR.") if o["ocr"] else "."))
        if raster:
            w = rasterized_writer(job, path, 300 if o["ocr"] else 200, "fra+eng" if o["ocr"] else None)
        else:
            w = PdfWriter(clone_from=r)
        title = o["title"].strip() or str((r.metadata or {}).get("/Title") or "").strip() or path.stem
        author = o["author"].strip() or str((r.metadata or {}).get("/Author") or "").strip()
        make_pdfa(w, title, author)
        dest = out_path(out, path, tag=tr(" (PDF-A)"))
        w.write(str(dest))
        job.log(tr("{name} : PDF/A-2b {v}.", name=path.name, v='(pages en images)' if raster else '(texte conservé)'))
        return dest


# --------------------------------------------------------------------------- scanner de documents


def find_document(im) -> list[tuple[float, float]] | None:
    """Coins (haut-gauche, haut-droit, bas-droit, bas-gauche) d'une feuille claire photographiée sur un fond plus
    sombre, ou None si aucune feuille nette n'est trouvée."""
    import numpy as np
    from PIL import ImageFilter, ImageOps

    small = im.copy()
    small.thumbnail((700, 700))
    sx, sy = im.width / small.width, im.height / small.height
    g = np.asarray(ImageOps.grayscale(small).filter(ImageFilter.GaussianBlur(2)), dtype=np.float32)
    # seuil d'Otsu
    hist = np.bincount(g.astype(np.uint8).ravel(), minlength=256).astype(np.float64)
    p = hist / hist.sum()
    omega, mu = np.cumsum(p), np.cumsum(p * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        sigma = (mu[-1] * omega - mu) ** 2 / (omega * (1 - omega))
    t = int(np.nanargmax(sigma))
    mask = (g > t).astype(np.uint8) * 255
    from PIL import Image

    m = Image.fromarray(mask).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    a = np.asarray(m) > 0
    h, w = a.shape
    if a.mean() < 0.2 or a.mean() > 0.97:
        return None
    # on garde la zone claire qui contient le centre (la feuille), pas les reflets isolés
    ys, xs = np.nonzero(a)
    s, d = xs + ys, xs - ys
    tl = (xs[s.argmin()], ys[s.argmin()])
    br = (xs[s.argmax()], ys[s.argmax()])
    tr = (xs[d.argmax()], ys[d.argmax()])
    bl = (xs[d.argmin()], ys[d.argmin()])
    quad = [tl, tr, br, bl]
    area = 0.5 * abs(sum(quad[i][0] * quad[(i + 1) % 4][1] - quad[(i + 1) % 4][0] * quad[i][1] for i in range(4)))
    if area < 0.2 * w * h:
        return None
    # la feuille doit occuper l'essentiel de la zone claire (sinon le fond est clair lui aussi)
    if a.sum() > area * 1.25:
        return None
    border = min(w, h) * 0.01
    if all(x <= border or x >= w - 1 - border for x, _ in quad) and all(y <= border or y >= h - 1 - border
                                                                         for _, y in quad):
        return None  # la feuille remplit déjà toute la photo
    return [(x * sx, y * sy) for x, y in quad]


def straighten(im, quad):
    from PIL import Image

    tl, tr, br, bl = quad
    wid = int(max(math.dist(tl, tr), math.dist(bl, br)))
    hei = int(max(math.dist(tl, bl), math.dist(tr, br)))
    return im.transform((wid, hei), Image.Transform.QUAD, data=(*tl, *bl, *br, *tr),
                        resample=Image.Resampling.BICUBIC)


def clean_scan(im, mode: str):
    """Fond blanchi uniformément (ombres et papier jauni retirés), puis couleur, gris ou noir et blanc."""
    import numpy as np
    from PIL import Image, ImageFilter, ImageOps

    if mode == "photo":
        return im
    small = im.copy()
    small.thumbnail((600, 600))
    k = max(3, (min(small.size) // 25) | 1)
    bg = small.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.GaussianBlur(k)).resize(im.size,
                                                                                            Image.Resampling.BILINEAR)
    a = np.asarray(im, dtype=np.float32)
    b = np.maximum(np.asarray(bg, dtype=np.float32), 1)
    norm = np.clip(a / b * 255 * 1.03, 0, 255)
    if mode == "color":
        # contraste un peu renforcé pour des encres franches
        norm = np.clip((norm - 25) * 255 / 230, 0, 255)
        return Image.fromarray(norm.astype(np.uint8), "RGB")
    gray = norm.mean(axis=2)
    if mode == "gray":
        return Image.fromarray(np.clip((gray - 25) * 255 / 230, 0, 255).astype(np.uint8), "L")
    bw = Image.fromarray(((gray > 170) * 255).astype(np.uint8), "L")
    return ImageOps.autocontrast(bw).convert("1")


PAPER = {"a4": (595.28, 841.89), "letter": (612, 792)}


@register
class DocumentScanner(BatchTool):
    id = "doc-scanner"
    name = "Scanner de documents (photos → PDF)"
    category = CAT
    description = ("Transforme des photos de documents prises au téléphone en un PDF net : feuille détectée et "
                   "redressée, ombres retirées, fond blanc, texte consultable (OCR).")
    keywords = "scanner scan photo téléphone document redresser perspective camscanner numériser papier feuille"
    extensions = ("jpg", "jpeg", "jfif", "png", "webp", "heic", "heif", "bmp", "tif", "tiff")
    combine = True
    options = [
        Opt("mode", "Rendu", "choice", "color", [("color", "Couleur, fond blanc (recommandé)"), ("gray", "Niveaux de gris"),
                                                  ("bw", "Noir et blanc (texte)"), ("photo", "Photo d'origine")]),
        Opt("crop", "Détecter et redresser la feuille", "bool", True,
            help="Fonctionne le mieux avec une feuille claire posée sur un fond plus sombre."),
        Opt("page", "Format des pages", "choice", "a4", [("a4", "A4"), ("letter", "Lettre US"),
                                                         ("fit", "Taille de la photo")]),
        Opt("ocr", "Rendre le texte consultable (OCR)", "bool", True),
        Opt("lang", "Langue du texte", "choice", "fra", [("fra", "Français"), ("fra+eng", "Français + anglais"),
                                                         ("eng", "Anglais")], visible_if=("ocr", (True,))),
        Opt("split", "Un PDF par photo", "bool", False),
        Opt("name", "Nom du fichier", "str", "Document numérisé", visible_if=("split", (False,))),
    ]

    def process_all(self, job, paths, o, out):
        import tempfile

        from ..images.essentiels import open_image
        from .ocr import embedded, open_api

        api = open_api(job, o["lang"]) if o["ocr"] and embedded() else None
        if o["ocr"] and api is None:
            job.log(tr("⚠ moteur OCR indisponible : PDF sans texte consultable."))
        pages: list[tuple[Path, object, tuple]] = []
        dpi = 200
        with tempfile.TemporaryDirectory(prefix="otb-scan-") as tmp:
            for i, p in enumerate(paths):
                job.check()
                job.fraction(i / len(paths) * 0.9)
                im = open_image(p).convert("RGB")
                if max(im.size) > 4200:
                    im.thumbnail((4200, 4200))
                found = find_document(im) if o["crop"] else None
                if found:
                    im = straighten(im, found)
                elif o["crop"]:
                    job.log(tr("{name} : feuille non détectée, photo gardée entière.", name=p.name))
                im = clean_scan(im, o["mode"])
                if o["page"] == "fit":
                    size = (im.width * 72 / dpi, im.height * 72 / dpi)
                else:
                    pw, ph = PAPER[o["page"]]
                    size = (ph, pw) if im.width > im.height else (pw, ph)
                    # résolution qui fait tenir la photo dans la page
                    dpi = max(100, min(400, int(max(im.width / (size[0] / 72), im.height / (size[1] / 72)))))
                if api:
                    img = Path(tmp) / f"p{i}.{'png' if o['mode'] == 'bw' else 'jpg'}"
                    im.save(img, dpi=(dpi, dpi), **({} if o["mode"] == "bw" else {"quality": 82}))
                    api.SetVariable("tessedit_create_pdf", "1")
                    api.SetVariable("user_defined_dpi", str(dpi))
                    base = Path(tmp) / f"p{i}"
                    if not api.ProcessPages(str(base), str(img)):
                        raise ToolError(tr("échec de la reconnaissance du texte : {name}", name=p.name))
                    page = PdfReader(str(base) + ".pdf").pages[0]
                else:
                    buf = io.BytesIO()
                    im.save(buf, "PDF", resolution=dpi, **({} if o["mode"] == "bw" else {"quality": 82}))
                    page = PdfReader(buf).pages[0]
                pages.append((p, page, size))
            if api:
                api.End()
            results = []
            groups = [[x] for x in pages] if o["split"] else [pages]
            for g in groups:
                w = PdfWriter()
                for _, pg, size in g:
                    _fit(w.add_page(pg), size)
                w.add_metadata({"/Producer": "OpenToolbox"})
                name = g[0][0].stem if o["split"] else (safe_name(o["name"].strip()) or tr("Document numérisé"))
                dest = unique_path(out / f"{name}.pdf")
                w.write(str(dest))
                results.append(dest)
        job.log(tr("{len_pages} page(s) numérisée(s).", len_pages=len(pages)))
        return results


def _fit(page, size) -> None:
    """Met la page à la taille voulue en centrant l'image sans la déformer."""
    from pypdf import Transformation
    from pypdf.generic import RectangleObject

    pw, ph = float(page.mediabox.width), float(page.mediabox.height)
    tw, th = size
    s = min(tw / pw, th / ph)
    page.add_transformation(Transformation().scale(s, s).translate((tw - pw * s) / 2, (th - ph * s) / 2))
    box = RectangleObject([0, 0, tw, th])
    page.mediabox = box
    page.cropbox = box
    page.trimbox = box
    page.artbox = box
    page.bleedbox = box
