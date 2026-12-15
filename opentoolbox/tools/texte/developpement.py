"""Outils interactifs : regex, comparaison de textes, couleurs, QR code, empreintes de fichiers."""
from __future__ import annotations

import colorsys
import difflib
import hashlib
import html
import io
import re
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPixmap, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QSplitter, QTextBrowser, QTextEdit, QVBoxLayout, QWidget,
)

from ...core import REGEX_SLOW, REGEX_TIMEOUT, BatchTool, Opt, OptionsForm, Tool, ToolError, error, header, mono_font
from .. import register
from ...i18n import N_, tr

CAT = "Texte et développement"


# --------------------------------------------------------------------------- regex


@register
class RegexTester(Tool):
    id = "regex"
    name = "Testeur d'expressions régulières"
    category = CAT
    description = "Teste une expression régulière (syntaxe Python) : correspondances surlignées, groupes, remplacement."
    keywords = "regex regexp expression régulière pattern"

    def create_widget(self):
        return RegexPage(self)


class RegexPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        form = QFormLayout()
        self.pattern = QLineEdit()
        self.pattern.setFont(mono_font())
        self.pattern.setPlaceholderText(tr(r"ex. (\w+)@(\w+)\.com"))
        form.addRow(tr("Expression"), self.pattern)
        flags = QHBoxLayout()
        self.fi = QCheckBox(tr("Ignorer la casse"))
        self.fm = QCheckBox(tr("Multiligne (^ $ par ligne)"))
        self.fs = QCheckBox(tr("Le point inclut les retours à la ligne"))
        self.fx = QCheckBox(tr("Mode verbeux"))
        for c in (self.fi, self.fm, self.fs, self.fx):
            flags.addWidget(c)
            c.toggled.connect(self.schedule)
        flags.addStretch()
        form.addRow("", flags)
        self.repl = QLineEdit()
        self.repl.setFont(mono_font())
        self.repl.setPlaceholderText(tr(r"remplacement (facultatif) — \1 ou \g<nom> pour les groupes"))
        form.addRow(tr("Remplacer par"), self.repl)
        lay.addLayout(form)
        split = QSplitter(Qt.Orientation.Vertical)
        self.text = QPlainTextEdit()
        self.text.setFont(mono_font())
        self.text.setPlaceholderText(tr("Texte à tester…"))
        split.addWidget(self.text)
        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setFont(mono_font())
        split.addWidget(self.result)
        lay.addWidget(split, 1)
        self.status = QLabel()
        lay.addWidget(self.status)
        self.timer = QTimer(self, singleShot=True, interval=200)
        self.timer.timeout.connect(self.update)
        for w in (self.pattern, self.repl):
            w.textChanged.connect(self.schedule)
        self.text.textChanged.connect(self.schedule)

    def schedule(self, *_):
        self.timer.start()

    def update(self):
        self.text.setExtraSelections([])
        pat = self.pattern.text()
        if not pat:
            self.result.clear()
            self.status.setText("")
            return
        flags = (re.I if self.fi.isChecked() else 0) | (re.M if self.fm.isChecked() else 0) | \
                (re.S if self.fs.isChecked() else 0) | (re.X if self.fx.isChecked() else 0)
        import regex

        try:
            rx = regex.compile(pat, flags)
        except regex.error as e:
            self.status.setText(tr("⚠ Expression invalide : {e}", e=e))
            self.status.setStyleSheet("color:#d33")
            return
        self.status.setStyleSheet("")
        text = self.text.toPlainText()
        import bisect
        import itertools

        try:
            matches = list(itertools.islice(rx.finditer(text, timeout=REGEX_TIMEOUT), 2000))
        except TimeoutError:
            self.result.clear()
            self.status.setText("⚠ " + tr(REGEX_SLOW))
            self.status.setStyleSheet("color:#d33")
            return
        sels = []
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(255, 200, 0, 140))
        astral = [i for i, ch in enumerate(text) if ord(ch) > 0xFFFF]  # caractères comptés 2 fois en UTF-16

        def u16(i: int) -> int:  # QTextCursor compte en unités UTF-16 (un emoji = 2)
            return i + bisect.bisect_left(astral, i)

        for m in matches:
            if m.end() == m.start():
                continue
            s = QTextEdit.ExtraSelection()
            c = QTextCursor(self.text.document())
            c.setPosition(u16(m.start()))
            c.setPosition(u16(m.end()), QTextCursor.MoveMode.KeepAnchor)
            s.cursor = c
            s.format = fmt
            sels.append(s)
        self.text.setExtraSelections(sels)
        lines = []
        names = {v: k for k, v in rx.groupindex.items()}
        for i, m in enumerate(matches, 1):
            lines.append(f"#{i}  [{m.start()}-{m.end()}]  «{m.group(0)}»")
            for g in range(1, (rx.groups or 0) + 1):
                lines.append(tr("     groupe {g}{v} : «{group_g}»", g=g, v=' (' + names[g] + ')' if g in names else '', group_g=m.group(g)))
        if self.repl.text():
            try:
                lines += ["", tr("— Résultat du remplacement —"), rx.sub(self.repl.text(), text, timeout=REGEX_TIMEOUT)]
            except (regex.error, IndexError) as e:
                lines += ["", tr("⚠ Remplacement invalide : {e}", e=e)]
            except TimeoutError:
                lines += ["", "⚠ " + tr(REGEX_SLOW)]
        self.result.setPlainText("\n".join(lines))
        self.status.setText(tr("{len_matches} correspondance(s)", len_matches=len(matches)))


# --------------------------------------------------------------------------- diff


@register
class DiffChecker(Tool):
    id = "diff"
    name = "Comparer deux textes"
    category = CAT
    description = "Met en évidence les lignes ajoutées, supprimées ou modifiées entre deux versions d'un texte."
    keywords = "diff différences comparer versions"

    def create_widget(self):
        return DiffPage(self)


class DiffPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        split = QSplitter(Qt.Orientation.Horizontal)
        self.a, self.b = QPlainTextEdit(), QPlainTextEdit()
        for w, ph in ((self.a, tr("Texte d'origine")), (self.b, tr("Texte modifié"))):
            w.setFont(mono_font())
            w.setPlaceholderText(ph)
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            btn = QPushButton(tr("Ouvrir un fichier…"))
            btn.clicked.connect(lambda _=False, w=w: self.load(w))
            bl.addWidget(w)
            bl.addWidget(btn)
            split.addWidget(box)
        lay.addWidget(split, 1)
        row = QHBoxLayout()
        go = QPushButton(tr("Comparer"))
        go.setDefault(True)
        go.clicked.connect(self.compare)
        self.icase = QCheckBox(tr("Ignorer la casse"))
        self.ispace = QCheckBox(tr("Ignorer les espaces"))
        self.only = QCheckBox(tr("Masquer les lignes identiques"))
        row.addWidget(go)
        for c in (self.icase, self.ispace, self.only):
            row.addWidget(c)
        row.addStretch()
        self.summary = QLabel()
        row.addWidget(self.summary)
        lay.addLayout(row)
        self.view = QTextBrowser()
        self.view.setFont(mono_font())
        lay.addWidget(self.view, 2)

    def load(self, w):
        p, _ = QFileDialog.getOpenFileName(self, tr("Ouvrir un fichier texte"))
        if p:
            from ..fichiers.dossiers import read_text_any

            w.setPlainText(read_text_any(Path(p))[0])  # UTF-8, UTF-16 ou ANSI (Bloc-notes, exports Excel…)

    def compare(self):
        A, B = self.a.toPlainText().splitlines(), self.b.toPlainText().splitlines()

        def norm(s):
            if self.icase.isChecked():
                s = s.casefold()
            if self.ispace.isChecked():
                s = " ".join(s.split())
            return s

        sm = difflib.SequenceMatcher(None, [norm(x) for x in A], [norm(x) for x in B], autojunk=False)
        rows, add, rem = [], 0, 0
        GREEN, RED, YEL = "#c8f0c8", "#f6c6c6", "#fbf0b0"

        def cell(n, txt, bg):
            t = html.escape(txt).replace(" ", "&nbsp;") or "&nbsp;"
            num = "" if n is None else str(n + 1)
            style = f' bgcolor="{bg}"' if bg else ""
            return f'<td align="right" style="color:#888">{num}</td><td{style}>{t}</td>'

        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                if self.only.isChecked():
                    rows.append('<tr><td></td><td style="color:#888">⋯</td><td></td><td style="color:#888">⋯</td></tr>')
                    continue
                for k in range(i2 - i1):
                    rows.append("<tr>" + cell(i1 + k, A[i1 + k], None) + cell(j1 + k, B[j1 + k], None) + "</tr>")
                continue
            n = max(i2 - i1, j2 - j1)
            rem += i2 - i1
            add += j2 - j1
            for k in range(n):
                ia, jb = i1 + k, j1 + k
                left = cell(ia, A[ia], RED if tag == "delete" or jb >= j2 else YEL) if ia < i2 else cell(None, "", None)
                right = cell(jb, B[jb], GREEN if tag == "insert" or ia >= i2 else YEL) if jb < j2 else cell(None, "", None)
                rows.append(f"<tr>{left}{right}</tr>")
        self.view.setHtml('<table width="100%" cellspacing="0" cellpadding="2">' + "".join(rows) + "</table>")
        self.summary.setText(tr("Les textes sont identiques.") if not (add or rem) else tr("+{add} ligne(s), −{rem} ligne(s)", add=add, rem=rem))


# --------------------------------------------------------------------------- couleurs


def srgb_to_oklch(r, g, b):
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = lin(r), lin(g), lin(b)
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    import math

    C = math.hypot(a, bb)
    H = math.degrees(math.atan2(bb, a)) % 360
    return L, C, H


def luminance(c: QColor) -> float:
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(c.red()) + 0.7152 * lin(c.green()) + 0.0722 * lin(c.blue())


def contrast(a: QColor, b: QColor) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def parse_color(s: str) -> QColor:
    s = s.strip()
    m = re.fullmatch(r"(rgba?)?\(?\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)(?:[,\s/]+([\d.]+%?))?\s*\)?", s, re.I)
    if m:
        c = QColor(int(m[2]), int(m[3]), int(m[4]))
        if m[5]:
            a = float(m[5].rstrip("%")) / (100 if m[5].endswith("%") else 1)
            c.setAlphaF(min(a, 1))
        return c
    m = re.fullmatch(r"hsla?\(\s*([\d.]+)(?:deg)?[,\s]+([\d.]+)%[,\s]+([\d.]+)%.*\)", s, re.I)
    if m:
        r, g, b = colorsys.hls_to_rgb(float(m[1]) / 360, float(m[3]) / 100, float(m[2]) / 100)
        return QColor.fromRgbF(r, g, b)
    if re.fullmatch(r"[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8}", s):
        s = "#" + s
    if re.fullmatch(r"#[0-9a-fA-F]{8}", s):  # CSS #RRGGBBAA → Qt #AARRGGBB
        s = "#" + s[7:9] + s[1:7]
    c = QColor(s)
    if not c.isValid():
        raise ValueError
    return c


@register
class ColorTool(Tool):
    id = "color"
    name = "Couleurs et contraste"
    category = CAT
    description = ("Convertit une couleur (HEX, RGB, HSL, OKLCH…), la prélève à l'écran, vérifie le contraste "
                   "WCAG et extrait la palette d'une image.")
    keywords = "couleur hex rgb hsl pipette palette contraste wcag"

    def create_widget(self):
        return ColorPage(self)


class ColorPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row = QHBoxLayout()
        self.input = QLineEdit("#3b82f6")
        self.input.setPlaceholderText("#3b82f6, rgb(59,130,246), hsl(217,91%,60%), tomato…")
        pick = QPushButton(tr("Choisir / pipette…"))
        pick.clicked.connect(self.pick)
        row.addWidget(QLabel(tr("Couleur :")))
        row.addWidget(self.input, 1)
        row.addWidget(pick)
        lay.addLayout(row)
        mid = QHBoxLayout()
        self.swatch = QLabel()
        self.swatch.setFixedSize(160, 160)
        mid.addWidget(self.swatch)
        self.grid = QGridLayout()
        mid.addLayout(self.grid, 1)
        lay.addLayout(mid)
        self.fields: dict[str, QLineEdit] = {}
        for i, k in enumerate(("HEX", "RGB", "HSL", "HSV", N_("CMJN"), "OKLCH", N_("Flottants"), N_("Contraste"))):
            e = QLineEdit()
            e.setReadOnly(True)
            e.setFont(mono_font())
            b = QPushButton(tr("Copier"))
            b.clicked.connect(lambda _=False, e=e: QGuiApplication.clipboard().setText(e.text()))
            self.grid.addWidget(QLabel(tr(k)), i, 0)
            self.grid.addWidget(e, i, 1)
            self.grid.addWidget(b, i, 2)
            self.fields[k] = e
        lay.addWidget(QLabel(tr("<b>Palette d'une image</b>")))
        prow = QHBoxLayout()
        pbtn = QPushButton(tr("Choisir une image…"))
        pbtn.clicked.connect(self.palette)
        prow.addWidget(pbtn)
        self.pal = QHBoxLayout()
        prow.addLayout(self.pal, 1)
        lay.addLayout(prow)
        lay.addStretch()
        self.input.textChanged.connect(self.update)
        self.update()

    def pick(self):
        c = QColorDialog.getColor(self.current() or QColor("white"), self, tr("Choisir une couleur"),
                                  QColorDialog.ColorDialogOption.ShowAlphaChannel)
        if c.isValid():
            self.input.setText(c.name(QColor.NameFormat.HexArgb if c.alpha() < 255 else QColor.NameFormat.HexRgb))

    def current(self) -> QColor | None:
        try:
            return parse_color(self.input.text())
        except ValueError:
            return None

    def update(self):
        c = self.current()
        if c is None:
            for e in self.fields.values():
                e.clear()
            self.swatch.setStyleSheet("border:1px solid gray;")
            return
        self.swatch.setStyleSheet(f"background:{c.name()}; border:1px solid gray; border-radius:8px;")
        r, g, b, a = c.red(), c.green(), c.blue(), c.alphaF()
        h, l_, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        hv, sv, vv = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        k = 1 - max(r, g, b) / 255
        cmyk = [0, 0, 0] if k == 1 else [(1 - x / 255 - k) / (1 - k) for x in (r, g, b)]
        L, C, H = srgb_to_oklch(r / 255, g / 255, b / 255)
        alpha = f" / {a:.2f}" if a < 1 else ""
        self.fields["HEX"].setText(c.name().upper() + (f"{c.alpha():02X}" if a < 1 else ""))
        self.fields["RGB"].setText(f"rgb({r} {g} {b}{alpha})")
        self.fields["HSL"].setText(f"hsl({h * 360:.0f} {s * 100:.0f}% {l_ * 100:.0f}%{alpha})")
        self.fields["HSV"].setText(f"hsv({hv * 360:.0f}, {sv * 100:.0f}%, {vv * 100:.0f}%)")
        self.fields["CMJN"].setText(tr("cmjn(") + ", ".join(f"{x * 100:.0f}%" for x in (*cmyk, k)) + ")")
        self.fields["OKLCH"].setText(f"oklch({L * 100:.1f}% {C:.3f} {H:.1f}{alpha})")
        self.fields["Flottants"].setText(f"{r / 255:.3f}, {g / 255:.3f}, {b / 255:.3f}, {a:.3f}")
        cw, cb = contrast(c, QColor("white")), contrast(c, QColor("black"))

        def grade(x):
            return "AAA" if x >= 7 else "AA" if x >= 4.5 else tr("AA gros texte") if x >= 3 else "insuffisant"

        self.fields["Contraste"].setText(tr("sur blanc {cw:.2f}:1 ({grade_cw}) • sur noir {cb:.2f}:1 ({grade_cb})", cw=cw, grade_cw=grade(cw), cb=cb, grade_cb=grade(cb)))

    def palette(self):
        p, _ = QFileDialog.getOpenFileName(self, tr("Choisir une image"), "", tr("Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff *.heic)"))
        if not p:
            return
        from ..images.essentiels import flatten, open_image

        try:
            im = flatten(open_image(Path(p))).convert("RGB")
        except ToolError as e:
            error(self, str(e))
            return
        im.thumbnail((300, 300))
        q = im.quantize(colors=8, method=0, kmeans=4)
        pal = q.getpalette()[: 8 * 3]
        counts = sorted(q.getcolors(), reverse=True)
        while self.pal.count():
            w = self.pal.takeAt(0).widget()
            if w:
                w.deleteLater()
        for _, idx in counts:
            hexa = "#{:02x}{:02x}{:02x}".format(*pal[idx * 3: idx * 3 + 3])
            b = QPushButton(hexa)
            b.setStyleSheet(f"background:{hexa}; color:{'black' if luminance(QColor(hexa)) > 0.4 else 'white'};"
                            "padding:10px; border-radius:6px;")
            b.clicked.connect(lambda _=False, h=hexa: self.input.setText(h))
            self.pal.addWidget(b)


# --------------------------------------------------------------------------- QR code


def wifi_escape(s: str) -> str:
    return re.sub(r'([\\;,:"])', r"\\\1", s)


@register
class QrCodeTool(Tool):
    id = "qrcode"
    name = "Générateur de QR code"
    category = CAT
    description = "Crée un QR code pour un lien, un texte, un accès Wi-Fi ou une carte de contact. Export PNG ou SVG."
    keywords = "qr code wifi lien vcard"

    def create_widget(self):
        return QrPage(self)


class QrPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        body = QHBoxLayout()
        left = QVBoxLayout()
        self.form = OptionsForm([
            Opt("kind", tr("Contenu"), "choice", "text", [("text", tr("Lien ou texte")), ("wifi", tr("Réseau Wi-Fi")), ("vcard", tr("Contact"))]),
            Opt("text", tr("Lien ou texte"), "str", "https://", visible_if=("kind", ("text",))),
            Opt("ssid", tr("Nom du réseau"), "str", "", visible_if=("kind", ("wifi",))),
            Opt("pw", tr("Mot de passe"), "str", "", visible_if=("kind", ("wifi",))),
            Opt("sec", tr("Sécurité"), "choice", "WPA", [("WPA", "WPA/WPA2/WPA3"), ("WEP", "WEP"), ("nopass", tr("Aucune"))],
                visible_if=("kind", ("wifi",))),
            Opt("hidden", tr("Réseau masqué"), "bool", False, visible_if=("kind", ("wifi",))),
            Opt("name", tr("Nom complet"), "str", "", visible_if=("kind", ("vcard",))),
            Opt("tel", tr("Téléphone"), "str", "", visible_if=("kind", ("vcard",))),
            Opt("email", tr("E-mail"), "str", "", visible_if=("kind", ("vcard",))),
            Opt("org", tr("Organisation"), "str", "", visible_if=("kind", ("vcard",))),
            Opt("url", tr("Site web"), "str", "", visible_if=("kind", ("vcard",))),
            Opt("ec", tr("Correction d'erreurs"), "choice", "M", [("L", tr("Faible (7 %)")), ("M", tr("Moyenne (15 %)")),
                                                              ("Q", tr("Élevée (25 %)")), ("H", tr("Maximale (30 %)"))]),
            Opt("fg", tr("Couleur"), "str", "#000000"),
            Opt("bg", tr("Fond"), "str", "#ffffff"),
        ])
        left.addWidget(self.form)
        btns = QHBoxLayout()
        for lab, fn in ((tr("Enregistrer en PNG…"), self.save_png), (tr("Enregistrer en SVG…"), self.save_svg),
                        (tr("Copier l'image"), self.copy)):
            b = QPushButton(lab)
            b.clicked.connect(fn)
            btns.addWidget(b)
        left.addLayout(btns)
        left.addStretch()
        body.addLayout(left, 1)
        self.preview = QLabel()
        self.preview.setFixedSize(320, 320)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.preview)
        lay.addLayout(body)
        lay.addStretch()
        self.form.changed.connect(self.render)
        self.img = None
        self.render()

    def payload(self) -> str:
        o = self.form.values()
        if o["kind"] == "wifi":
            return (f"WIFI:T:{o['sec']};S:{wifi_escape(o['ssid'])};"
                    + (f"P:{wifi_escape(o['pw'])};" if o["sec"] != "nopass" else "")
                    + ("H:true;" if o["hidden"] else "") + ";")
        if o["kind"] == "vcard":
            def esc(v: str) -> str:  # RFC 2426 : \\ ; , et retours à la ligne échappés (pas de champ injecté)
                v = v.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
                return v.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")

            def one_line(v: str) -> str:
                return " ".join(v.split())

            lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{esc(o['name'].strip())}"]
            parts = o["name"].split()
            if parts:
                lines.append(f"N:{esc(parts[-1])};{esc(' '.join(parts[:-1]))};;;")
            for k, tag in (("tel", "TEL"), ("email", "EMAIL"), ("org", "ORG"), ("url", "URL")):
                if o[k].strip():
                    val = esc(o[k].strip()) if k == "org" else one_line(o[k])
                    lines.append(f"{tag}:{val}")
            return "\n".join(lines + ["END:VCARD"])
        return o["text"]

    def build(self):
        import qrcode
        from qrcode.constants import ERROR_CORRECT_H, ERROR_CORRECT_L, ERROR_CORRECT_M, ERROR_CORRECT_Q

        ec = {"L": ERROR_CORRECT_L, "M": ERROR_CORRECT_M, "Q": ERROR_CORRECT_Q, "H": ERROR_CORRECT_H}[self.form.values()["ec"]]
        qr = qrcode.QRCode(error_correction=ec, box_size=10, border=4)
        qr.add_data(self.payload())
        qr.make(fit=True)
        return qr

    def render(self):
        o = self.form.values()
        try:
            qr = self.build()
            self.img = qr.make_image(fill_color=o["fg"], back_color=o["bg"]).get_image().convert("RGB")
        except Exception as e:  # noqa: BLE001
            self.img = None
            self.preview.setText(f"⚠ {e}")
            return
        buf = io.BytesIO()
        self.img.save(buf, "PNG")
        qimg = QImage.fromData(buf.getvalue())
        self.preview.setPixmap(QPixmap.fromImage(qimg).scaled(
            320, 320, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation))

    def save_png(self):
        if not self.img:
            return
        p, _ = QFileDialog.getSaveFileName(self, tr("Enregistrer"), "qrcode.png", tr("PNG (*.png)"))
        if p:
            self.img.resize((self.img.width * 2, self.img.height * 2), 0).save(p)

    def save_svg(self):
        import qrcode.image.svg

        p, _ = QFileDialog.getSaveFileName(self, tr("Enregistrer"), "qrcode.svg", tr("SVG (*.svg)"))
        if p:
            img = self.build().make_image(image_factory=qrcode.image.svg.SvgPathFillImage)
            img.save(p)

    def copy(self):
        if self.preview.pixmap():
            QGuiApplication.clipboard().setPixmap(self.preview.pixmap())


# --------------------------------------------------------------------------- empreintes de fichiers


@register
class HashFiles(BatchTool):
    id = "hash-files"
    name = "Empreintes de fichiers (checksum)"
    category = CAT
    description = "Calcule SHA-256, MD5… d'un fichier téléchargé et compare-la à l'empreinte attendue."
    keywords = "sha256 md5 checksum vérifier intégrité"
    writes_output = False
    run_label = "Calculer"
    options = [
        Opt("alg", "Algorithme", "choice", "sha256", [("sha256", "SHA-256"), ("sha512", "SHA-512"), ("sha1", "SHA-1"),
                                                     ("md5", "MD5"), ("blake2b", "BLAKE2b"), ("all", "Tous")]),
        Opt("expected", "Empreinte attendue (facultatif)", "str", "", placeholder="collez l'empreinte publiée"),
    ]

    def process(self, job, path, o, out):
        algs = ["md5", "sha1", "sha256", "sha512", "blake2b"] if o["alg"] == "all" else [o["alg"]]
        hs = [hashlib.new(a) for a in algs]
        size = path.stat().st_size or 1
        done = 0
        with open(path, "rb") as f:
            while chunk := f.read(4 << 20):
                job.check()
                for h in hs:
                    h.update(chunk)
                done += len(chunk)
                job.fraction(done / size)
        lines = [f"■ {path.name}"] + [f"  {a.upper():<8} {h.hexdigest()}" for a, h in zip(algs, hs)]
        exp = o["expected"].strip().lower()
        if exp:
            ok = any(h.hexdigest() == exp for h in hs)
            lines.append(tr("  ✔ Correspond à l'empreinte attendue.") if ok else tr("  ✖ NE correspond PAS à l'empreinte attendue !"))
        job.log("\n".join(lines))
        return None
