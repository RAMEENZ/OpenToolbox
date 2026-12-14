"""Outils texte : transformations instantanées entrée → résultat, et générateurs."""
from __future__ import annotations

import base64
import binascii
import datetime as dt
import hashlib
import json
import math
import random
import re
import secrets
import string
import unicodedata
import urllib.parse
import uuid
from collections import Counter

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from ...core import Opt, OptionsForm, Tool, ToolError, copy_text, header, mono_font, panel, utc_from_timestamp
from .. import register
from ...i18n import N_, tr

CAT = "Texte et développement"


# --------------------------------------------------------------------------- bases


def clean_text(s):
    """Remplace les demi-caractères UTF-16 isolés (« \\ud800 », possibles depuis un client MCP ou un collage
    abîmé), que ni l'encodage UTF-8 ni la plupart des bibliothèques n'acceptent."""
    if isinstance(s, str) and any("\ud800" <= c <= "\udfff" for c in s):
        return s.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return s


def _guarded(fn):
    """Filet de sécurité commun à transform() et generate() : textes nettoyés, imbrication démesurée refusée
    proprement (sinon RecursionError dans json, yaml, xml…)."""
    import functools

    @functools.wraps(fn)
    def run(self, *args):
        args = tuple({k: clean_text(v) for k, v in a.items()} if isinstance(a, dict) else clean_text(a) for a in args)
        try:
            return fn(self, *args)
        except RecursionError:
            raise ToolError(tr("texte trop imbriqué ou trop complexe pour être traité.")) from None
    run._guarded = True
    return run


class _Guarded:
    _method = ""

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        fn = cls.__dict__.get(cls._method)
        if fn is not None and not getattr(fn, "_guarded", False):
            setattr(cls, cls._method, _guarded(fn))


class TransformTool(_Guarded, Tool):
    _method = "transform"
    options: list[Opt] = []
    input_label = "Entrée"
    output_label = "Résultat"
    placeholder = "Saisissez ou collez du texte ici…"
    monospace = True

    def transform(self, text: str, o: dict) -> str:
        raise NotImplementedError

    def create_widget(self):
        return TransformPage(self)


class TransformPage(QWidget):
    def __init__(self, tool: TransformTool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        self.form = OptionsForm(tool.options, memory_key=tool.id) if tool.options else None
        if self.form:
            box, bl = panel(tr("Réglages"), self.form)
            lay.addWidget(box)
            self.form.changed.connect(self.schedule)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.inp = QPlainTextEdit()
        self.inp.setPlaceholderText(tool.placeholder)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        if tool.monospace:
            self.inp.setFont(mono_font())
            self.out.setFont(mono_font())
        for title, w in ((tool.input_label, self.inp), (tool.output_label, self.out)):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.addWidget(QLabel(f"<b>{title}</b>"))
            bl.addWidget(w)
            split.addWidget(box)
        lay.addWidget(split, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        row = QHBoxLayout()
        for label, fn in ((tr("Coller"), self.paste), (tr("Ouvrir un fichier…"), self.open_file), (tr("Effacer"), self.inp.clear),
                          (tr("↺ Utiliser le résultat comme entrée"), self.swap), (tr("Copier le résultat"), self.copy),
                          (tr("Enregistrer…"), self.save)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
            if fn == self.inp.clear:
                row.addStretch()
        lay.addWidget(self.status)
        lay.addLayout(row)
        self.timer = QTimer(self, singleShot=True, interval=150)
        self.timer.timeout.connect(self.update_output)
        self.inp.textChanged.connect(self.schedule)
        self.update_output()

    def schedule(self):
        self.timer.start()

    def update_output(self):
        text = self.inp.toPlainText()
        try:
            res = self.tool.transform(text, self.form.values() if self.form else {})
            self.out.setPlainText(res)
            self.status.setText("")
            self.status.setStyleSheet("")
        except Exception as e:  # noqa: BLE001 (une saisie invalide ne doit jamais faire planter la page)
            self.out.setPlainText("")
            self.status.setText(f"⚠ {e}")
            self.status.setStyleSheet("color: #d33;")

    def paste(self):
        self.inp.setPlainText(QGuiApplication.clipboard().text())

    def copy(self):
        QGuiApplication.clipboard().setText(self.out.toPlainText())
        self.status.setText(tr("Copié dans le presse-papiers."))
        self.status.setStyleSheet("")

    def swap(self):
        self.inp.setPlainText(self.out.toPlainText())

    def open_file(self):
        p, _ = QFileDialog.getOpenFileName(self, tr("Ouvrir un fichier texte"))
        if p:
            from pathlib import Path

            from ..fichiers.dossiers import read_text_any

            self.inp.setPlainText(read_text_any(Path(p))[0])  # UTF-8, UTF-16 ou ANSI (Bloc-notes, exports Excel…)

    def save(self):
        p, _ = QFileDialog.getSaveFileName(self, tr("Enregistrer le résultat"))
        if p:
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.out.toPlainText())


class GeneratorTool(_Guarded, Tool):
    _method = "generate"
    options: list[Opt] = []

    def generate(self, o: dict) -> str:
        raise NotImplementedError

    def create_widget(self):
        return GeneratorPage(self)


class GeneratorPage(QWidget):
    def __init__(self, tool: GeneratorTool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        self.form = OptionsForm(tool.options, memory_key=tool.id)
        box, bl = panel(tr("Réglages"), self.form)
        lay.addWidget(box)
        row = QHBoxLayout()
        gen = QPushButton(tr("↻  Générer"))
        gen.setProperty("primary", True)
        gen.setDefault(True)
        gen.clicked.connect(self.generate)
        cp = QPushButton(tr("📋  Copier"))
        cp.clicked.connect(lambda: copy_text(self.out.toPlainText(), secret=tool.sensitive))
        row.addWidget(gen)
        row.addWidget(cp)
        row.addStretch()
        lay.addLayout(row)
        self.out = QPlainTextEdit()
        self.out.setFont(mono_font())
        lay.addWidget(self.out, 1)
        self.form.changed.connect(self.generate)
        self.generate()

    def generate(self):
        try:
            self.out.setPlainText(self.tool.generate(self.form.values()))
        except ToolError as e:
            self.out.setPlainText(f"⚠ {e}")


# --------------------------------------------------------------------------- transformations


@register
class JsonFormatter(TransformTool):
    id = "json"
    name = "Formateur JSON"
    category = CAT
    description = "Valide, indente, minifie ou trie un JSON. Les erreurs indiquent la ligne et la colonne."
    keywords = "json beautify minify valider"
    options = [
        Opt("mode", "Mode", "choice", "pretty", [("pretty", "Indenter"), ("min", "Minifier")]),
        Opt("indent", "Indentation", "choice", 2, [(2, "2 espaces"), (4, "4 espaces"), ("\t", "Tabulation")],
            visible_if=("mode", ("pretty",))),
        Opt("sort", "Trier les clés", "bool", False),
        Opt("ascii", "Échapper les caractères non ASCII", "bool", False),
    ]

    def transform(self, text, o):
        if not text.strip():
            return ""
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise ToolError(tr("JSON invalide ligne {lineno}, colonne {colno} : {msg}", lineno=e.lineno, colno=e.colno, msg=e.msg))
        if o["mode"] == "min":
            return json.dumps(data, separators=(",", ":"), sort_keys=o["sort"], ensure_ascii=o["ascii"])
        return json.dumps(data, indent=o["indent"], sort_keys=o["sort"], ensure_ascii=o["ascii"])


@register
class Base64Tool(TransformTool):
    id = "base64"
    name = "Base64"
    category = CAT
    description = "Encode ou décode du texte en Base64 (standard ou compatible URL)."
    keywords = "encoder décoder base64url"
    options = [
        Opt("mode", "Mode", "choice", "enc", [("enc", "Encoder"), ("dec", "Décoder")]),
        Opt("url", "Variante URL (- et _)", "bool", False),
    ]

    def transform(self, text, o):
        if o["mode"] == "enc":
            b = text.encode("utf-8")
            return (base64.urlsafe_b64encode(b) if o["url"] else base64.b64encode(b)).decode()
        s = re.sub(r"\s+", "", text)
        if not s:
            return ""
        s += "=" * (-len(s) % 4)
        try:
            raw = (base64.urlsafe_b64decode(s) if o["url"] or "-" in s or "_" in s
                   else base64.b64decode(s, validate=True))
        except (ValueError, binascii.Error):  # caractères hors Base64 (accents, ponctuation…)
            raise ToolError(tr("ce texte n'est pas du Base64 valide."))
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return tr("(données binaires, {len_raw} octets)\n", len_raw=len(raw)) + raw.hex(" ", 1)


@register
class UrlTool(TransformTool):
    id = "url"
    name = "Encodeur et analyseur d'URL"
    category = CAT
    description = "Encode/décode les caractères spéciaux d'une URL, ou détaille ses composants et paramètres."
    keywords = "percent encode query paramètres"
    options = [Opt("mode", "Mode", "choice", "parse",
                   [("parse", "Analyser"), ("enc", "Encoder"), ("dec", "Décoder")])]

    def transform(self, text, o):
        if o["mode"] == "enc":
            return urllib.parse.quote(text, safe="")
        if o["mode"] == "dec":
            return urllib.parse.unquote_plus(text)
        lines = []
        for url in text.split():
            u = urllib.parse.urlsplit(url)
            lines += [f"URL : {url}", tr("  Schéma : {scheme}", scheme=u.scheme), tr("  Hôte : {v}", v=u.hostname or '')]
            if u.port:
                lines.append(f"  Port : {u.port}")
            if u.username:
                lines.append(f"  Utilisateur : {u.username}")
            lines.append(f"  Chemin : {urllib.parse.unquote(u.path)}")
            for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True):
                lines.append(f"  ? {k} = {v}")
            if u.fragment:
                lines.append(f"  # {urllib.parse.unquote(u.fragment)}")
            lines.append("")
        return "\n".join(lines)


TRACKERS = re.compile(
    r"^(utm_\w+|fbclid|gclid|gclsrc|dclid|gbraid|wbraid|msclkid|mc_cid|mc_eid|igshid|igsh|si|yclid|_hsenc|_hsmi|"
    r"__hssc|__hstc|__hsfp|hsCtaTracking|mkt_tok|oly_anon_id|oly_enc_id|vero_id|wickedid|twclid|ttclid|"
    r"rb_clickid|s_cid|ref_src|ref_url|spm|scm|share_id|feature|pp|trk|trkCampaign|ncid|sr_share)$", re.I)
URL_RE = re.compile(r"https?://[^\s<>\"']+")


def clean_url(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    # liens de redirection courants
    if host.endswith("google.com") and u.path == "/url":
        q = dict(urllib.parse.parse_qsl(u.query))
        if "q" in q or "url" in q:
            return clean_url(q.get("q") or q["url"])
    params = [(k, v) for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True) if not TRACKERS.match(k)]
    if "amazon." in host:
        m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", u.path)
        if m:
            return f"{u.scheme}://{u.netloc}/dp/{m.group(1)}"
    return urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, urllib.parse.urlencode(params), u.fragment))


@register
class CleanLinks(TransformTool):
    id = "clean-links"
    name = "Nettoyer des liens"
    category = CAT
    description = "Retire les paramètres de pistage (utm_*, fbclid, gclid…) de tous les liens d'un texte."
    keywords = "tracking pistage utm fbclid url propre"
    monospace = False

    def transform(self, text, o):
        n = 0

        def repl(m):
            nonlocal n
            c = clean_url(m.group(0))
            n += c != m.group(0)
            return c

        res = URL_RE.sub(repl, text)
        return res


def split_words(s: str) -> list[str]:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    return [w for w in re.split(r"[^0-9A-Za-zÀ-ÖØ-öø-ÿ]+", s) if w]


@register
class CaseConverter(TransformTool):
    id = "case"
    name = "Changer la casse"
    category = CAT
    description = "MAJUSCULES, minuscules, Titre, Phrase, camelCase, snake_case, kebab-case…"
    keywords = "majuscule minuscule camel snake kebab"
    options = [Opt("mode", "Style", "choice", "upper", [
        ("upper", "MAJUSCULES"), ("lower", "minuscules"), ("title", "Casse De Titre"), ("sentence", "Casse de phrase"),
        ("camel", "camelCase"), ("pascal", "PascalCase"), ("snake", "snake_case"), ("const", "CONSTANT_CASE"),
        ("kebab", "kebab-case"), ("dot", "dot.case"), ("swap", "iNVERSER la casse"), ("alt", "aLtErNé")])]

    def transform(self, text, o):
        m = o["mode"]
        if m == "upper":
            return text.upper()
        if m == "lower":
            return text.lower()
        if m == "title":
            return re.sub(r"\w[\w'’]*", lambda x: x.group(0)[0].upper() + x.group(0)[1:].lower(), text)
        if m == "sentence":
            low = text.lower()
            return re.sub(r"(^\s*|[.!?…]\s+)(\w)", lambda x: x.group(1) + x.group(2).upper(), low)
        if m == "swap":
            return text.swapcase()
        if m == "alt":
            return "".join(c.upper() if i % 2 else c.lower() for i, c in enumerate(text))
        out = []
        for line in text.splitlines() or [""]:
            w = split_words(line)
            if m == "camel":
                out.append("".join([w[0].lower()] + [x.capitalize() for x in w[1:]]) if w else "")
            elif m == "pascal":
                out.append("".join(x.capitalize() for x in w))
            elif m == "snake":
                out.append("_".join(x.lower() for x in w))
            elif m == "const":
                out.append("_".join(x.upper() for x in w))
            elif m == "kebab":
                out.append("-".join(x.lower() for x in w))
            elif m == "dot":
                out.append(".".join(x.lower() for x in w))
        return "\n".join(out)


HIDDEN = {
    "​": "", "‌": "", "‍": "", "⁠": "", "﻿": "", "­": "", "‎": "", "‏": "",
    "‪": "", "‫": "", "‬": "", "‭": "", "‮": "", "⁦": "", "⁧": "", "⁨": "",
    "⁩": "", " ": " ", " ": " ", " ": " ", " ": " ", " ": " ", "　": " ",
}


@register
class CleanText(TransformTool):
    id = "clean-text"
    name = "Nettoyer du texte"
    category = CAT
    description = "Supprime les caractères invisibles, espaces superflus, sauts de ligne et guillemets typographiques."
    keywords = "invisible espace insécable zero width retour ligne"
    monospace = False
    options = [
        Opt("hidden", "Supprimer les caractères invisibles et espaces spéciaux", "bool", True),
        Opt("spaces", "Réduire les espaces multiples", "bool", True),
        Opt("trim", "Supprimer les espaces en début/fin de ligne", "bool", True),
        Opt("blank", "Réduire les lignes vides multiples", "bool", True),
        Opt("join", "Fusionner les lignes coupées (texte copié d'un PDF)", "bool", False),
        Opt("quotes", "Guillemets et apostrophes droits (\" ')", "bool", False),
        Opt("dashes", "Tirets longs → tiret simple", "bool", False),
    ]

    def transform(self, text, o):
        if o["hidden"]:
            text = text.translate(str.maketrans(HIDDEN))
        if o["quotes"]:
            text = text.translate(str.maketrans({"“": '"', "”": '"', "„": '"', "«": '"', "»": '"', "‘": "'", "’": "'",
                                                 "‚": "'", "′": "'"}))
        if o["dashes"]:
            text = text.replace("—", "-").replace("–", "-")
        if o["join"]:
            text = re.sub(r"(?<![.!?:;\n])\n(?!\n)", " ", text)
            text = re.sub(r"-\s+(?=[a-zà-ÿ])", "", text)
        if o["spaces"]:
            text = re.sub(r"[ \t]{2,}", " ", text)
        if o["trim"]:
            text = "\n".join(line.strip() for line in text.splitlines())
        if o["blank"]:
            text = re.sub(r"\n{3,}", "\n\n", text)
        return text


@register
class SortLines(TransformTool):
    id = "lines"
    name = "Trier et dédoublonner des lignes"
    category = CAT
    description = "Trie, inverse, mélange, numérote ou supprime les doublons et lignes vides d'une liste."
    keywords = "liste tri unique doublons"
    options = [
        Opt("sort", "Tri", "choice", "asc", [("none", "Aucun"), ("asc", "A → Z"), ("desc", "Z → A"), ("natural", "Naturel (2 < 10)"),
                                            ("len", "Par longueur"), ("rev", "Inverser l'ordre"), ("shuffle", "Mélanger")]),
        Opt("unique", "Supprimer les doublons", "bool", True),
        Opt("icase", "Ignorer la casse", "bool", True),
        Opt("empty", "Supprimer les lignes vides", "bool", True),
        Opt("number", "Numéroter", "bool", False),
    ]

    def transform(self, text, o):
        lines = text.splitlines()
        if o["empty"]:
            lines = [x for x in lines if x.strip()]
        if o["unique"]:
            seen, res = set(), []
            for x in lines:
                k = x.casefold() if o["icase"] else x
                if k not in seen:
                    seen.add(k)
                    res.append(x)
            lines = res
        key = (lambda s: s.casefold()) if o["icase"] else (lambda s: s)
        s = o["sort"]
        if s == "asc":
            lines.sort(key=key)
        elif s == "desc":
            lines.sort(key=key, reverse=True)
        elif s == "natural":
            lines.sort(key=lambda x: [int(t) if t.isdecimal() else t.casefold() for t in re.split(r"(\d+)", x)])
        elif s == "len":
            lines.sort(key=len)
        elif s == "rev":
            lines.reverse()
        elif s == "shuffle":
            random.shuffle(lines)
        if o["number"]:
            w = len(str(len(lines)))
            lines = [f"{i + 1:>{w}}. {x}" for i, x in enumerate(lines)]
        return "\n".join(lines)


@register
class WordCounter(TransformTool):
    id = "word-count"
    name = "Compteur de mots"
    category = CAT
    description = "Mots, caractères, phrases, paragraphes, temps de lecture et mots les plus fréquents."
    keywords = "compter caractères statistiques lecture"
    output_label = "Statistiques"
    monospace = False

    def transform(self, text, o):
        words = re.findall(r"[\wÀ-ÿ'’-]+", text)
        sentences = [s for s in re.split(r"[.!?…]+(?:\s|$)", text) if s.strip()]
        paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
        n = len(words)

        def minutes(wpm):
            m = n / wpm
            return f"{int(m)} min {int(m % 1 * 60)} s"

        stop = set("le la les de des du un une et à a en pour que qui dans sur au aux par pas ce se ne il elle on est "
                   "the of and to in is it that for on with as are be this was".split())
        top = Counter(w.lower() for w in words if len(w) > 2 and w.lower() not in stop).most_common(10)
        lines = [
            tr("Mots : {n}", n=n),
            tr("Caractères : {len_text}", len_text=len(text)),
            tr("Caractères sans espaces : {len}", len=len(''.join(text.split()))),
            tr("Phrases : {n}", n=len(sentences)),
            tr("Paragraphes : {n}", n=len(paragraphs)),
            tr("Lignes : {len}", len=len(text.splitlines())),
            tr("Mots uniques : {len}", len=len(set(w.lower() for w in words))),
            tr("Longueur moyenne des mots : {sum:.1f}", sum=sum(map(len, words)) / n) if n else tr("Longueur moyenne des mots : 0"),
            tr("Temps de lecture (230 mots/min) : {minutes}", minutes=minutes(230)),
            tr("Temps de parole (130 mots/min) : {minutes}", minutes=minutes(130)),
            "",
            tr("Mots les plus fréquents :"),
        ]
        lines += [f"  {w} × {c}" for w, c in top]
        return "\n".join(lines)


@register
class UnicodeInspector(TransformTool):
    id = "unicode"
    name = "Inspecteur Unicode"
    category = CAT
    description = "Affiche chaque caractère avec son code, son nom et sa catégorie. Signale les caractères invisibles."
    keywords = "caractère code point emoji invisible"

    def transform(self, text, o):
        lines = []
        for ch in text[:5000]:
            cp = ord(ch)
            name = unicodedata.name(ch, "")
            if not name:
                name = {9: "TABULATION", 10: "SAUT DE LIGNE", 13: "RETOUR CHARIOT"}.get(cp, "(sans nom)")
            cat = unicodedata.category(ch)
            flag = " ⚠ invisible" if ch in HIDDEN or cat in ("Cf", "Zl", "Zp") else ""
            shown = ch if cat[0] not in "CZ" else " "
            lines.append(f"{shown}  U+{cp:04X}  {cat}  {name}{flag}  utf-8: {ch.encode('utf-8').hex(' ')}")
        if len(text) > 5000:
            lines.append(tr("… (limité aux 5000 premiers caractères)"))
        return "\n".join(lines)


@register
class HashText(TransformTool):
    id = "hash-text"
    name = "Empreintes de texte (hash)"
    category = CAT
    description = "Calcule MD5, SHA-1, SHA-256, SHA-512, SHA-3 et BLAKE2 d'un texte. Pour des fichiers, voir « Empreintes de fichiers »."
    keywords = "md5 sha256 sha1 checksum hash"
    options = [Opt("hmac", "Clé HMAC (optionnelle)", "password", "")]

    def transform(self, text, o):
        import hmac

        data = text.encode("utf-8")
        res = []
        for alg in ("md5", "sha1", "sha224", "sha256", "sha384", "sha512", "sha3_256", "sha3_512", "blake2b", "blake2s"):
            if o["hmac"]:
                h = hmac.new(o["hmac"].encode(), data, alg).hexdigest()
            else:
                h = hashlib.new(alg, data).hexdigest()
            res.append(f"{alg.upper():<9} {h}")
        res.append(f"CRC32     {binascii.crc32(data):08x}")
        return "\n".join(res)


def b64url_json(part: str):
    try:
        raw = base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
        return json.loads(raw)
    except (ValueError, binascii.Error) as e:  # UnicodeDecodeError et JSONDecodeError sont des ValueError
        raise ToolError(tr("jeton mal formé : {e}", e=e)) from None


@register
class JwtDecoder(TransformTool):
    id = "jwt"
    name = "Décodeur JWT"
    category = CAT
    description = "Affiche l'en-tête et le contenu d'un jeton JWT, avec ses dates d'émission et d'expiration. (La signature n'est pas vérifiée.)"
    keywords = "token jeton json web oauth"
    placeholder = "eyJhbGciOi…"

    def transform(self, text, o):
        tok = text.strip()
        if tok.lower().startswith("bearer "):
            tok = tok[7:].strip()
        if not tok:
            return ""
        parts = tok.split(".")
        if len(parts) == 5:
            hdr = b64url_json(parts[0])
            return tr("JWE (chiffré) — seul l'en-tête est lisible :\n") + json.dumps(hdr, indent=2, ensure_ascii=False)
        if len(parts) != 3:
            raise ToolError(tr("un JWT contient 3 parties séparées par des points."))
        try:
            hdr, payload = b64url_json(parts[0]), b64url_json(parts[1])
        except (ValueError, binascii.Error) as e:
            raise ToolError(tr("jeton mal formé : {e}", e=e))
        lines = [tr("En-tête :"), json.dumps(hdr, indent=2, ensure_ascii=False), "", tr("Contenu :"),
                 json.dumps(payload, indent=2, ensure_ascii=False), ""]
        now = dt.datetime.now(dt.timezone.utc)
        claims = payload if isinstance(payload, dict) else {}  # le contenu d'un JWT peut être un texte ou une liste
        for k, lab in (("iat", tr("Émis le")), ("nbf", tr("Valide à partir du")), ("exp", tr("Expire le"))):
            if isinstance(claims.get(k), (int, float)) and not isinstance(claims.get(k), bool):
                try:
                    d = utc_from_timestamp(claims[k])
                    shown = _to_local(d)
                except (OSError, OverflowError, ValueError):
                    lines.append(tr("{lab} : date invalide ({v})", lab=lab, v=claims[k]))
                    continue
                lines.append(f"{lab} : {shown:%d/%m/%Y %H:%M:%S}")
                if k == "exp":
                    lines.append(tr("⚠ Jeton expiré") if d < now else tr("✓ Encore valide ({d} restant)", d=_duration(d - now)))
        alg = hdr.get("alg", "?") if isinstance(hdr, dict) else "?"
        lines.append(tr("Algorithme : {alg}  —  signature non vérifiée", alg=alg))
        return "\n".join(lines)


_JOURS = (N_("lundi"), N_("mardi"), N_("mercredi"), N_("jeudi"), N_("vendredi"), N_("samedi"), N_("dimanche"))
_MOIS = (N_("janvier"), N_("février"), N_("mars"), N_("avril"), N_("mai"), N_("juin"), N_("juillet"), N_("août"), N_("septembre"), N_("octobre"),
         N_("novembre"), N_("décembre"))  # %A et %B suivraient la langue du système (souvent l'anglais)


def _duration(td: dt.timedelta) -> str:
    """« 2 349 jours, 10 h 28 min » (str(timedelta) s'affiche en anglais, avec des microsecondes)."""
    s = int(td.total_seconds())
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    parts = ([f"{d:,} jour{'s' if d > 1 else ''}".replace(",", " ")] if d else []) + ([f"{h} h"] if h else [])
    return ", ".join(parts + [f"{m} min"]) if (parts or m) else tr("moins d'une minute")


def _to_local(d: dt.datetime) -> dt.datetime:
    """d en heure locale. d naïf : lu comme une heure locale. Les règles d'heure d'été du système sont appliquées
    (d.astimezone()) ; seulement si le système refuse la date (Windows : avant 1970), on garde le décalage actuel."""
    try:
        return d.astimezone()
    except (OverflowError, OSError, ValueError):
        now_tz = dt.datetime.now().astimezone().tzinfo or dt.timezone.utc
        return d.replace(tzinfo=now_tz) if d.tzinfo is None else d.astimezone(now_tz)


@register
class TimestampConverter(TransformTool):
    id = "timestamp"
    name = "Convertisseur de dates (timestamp)"
    category = CAT
    description = "Convertit un timestamp Unix (s, ms, µs) ou une date en tous les formats courants. Vide = maintenant."
    keywords = "unix epoch date heure iso 8601"
    placeholder = "1700000000, 1700000000000, 2026-12-10T15:30:00Z, maintenant…"
    monospace = False

    def transform(self, text, o):
        s = text.strip()
        if not s or s.lower() in ("now", "maintenant"):
            d = dt.datetime.now(dt.timezone.utc)
        elif re.fullmatch(r"-?\d+(\.\d+)?", s):
            v = float(s)
            unit = "s"
            if abs(v) > 1e17:
                v, unit = v / 1e9, "ns"
            elif abs(v) > 1e14:
                v, unit = v / 1e6, "µs"
            elif abs(v) > 1e11:
                v, unit = v / 1e3, "ms"
            try:
                d = utc_from_timestamp(v)
            except (OverflowError, OSError, ValueError):
                raise ToolError(tr("horodatage hors des limites représentables (an 1 à 9999).")) from None
            s = tr("{s} (détecté : {unit})", s=s, unit=unit)
        else:
            d = None
            try:
                d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
            except ValueError:
                from email.utils import parsedate_to_datetime

                for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d"):
                    try:
                        d = dt.datetime.strptime(s, fmt)
                        break
                    except ValueError:
                        pass
                if d is None:
                    try:
                        d = parsedate_to_datetime(s)
                    except (TypeError, ValueError):
                        raise ToolError(tr("format de date non reconnu."))
            if d.tzinfo is None:
                d = _to_local(d)
        try:
            local = _to_local(d)
            utc = d.astimezone(dt.timezone.utc)
            d.timestamp()
        except (OverflowError, OSError, ValueError):
            raise ToolError(tr("date hors des limites représentables (an 1 à 9999).")) from None
        delta = d - dt.datetime.now(dt.timezone.utc)
        secs = abs(delta.total_seconds())
        if secs < 60:
            rel = tr("maintenant")
        else:
            for unit, n in ((tr("an(s)"), 31557600), (tr("jour(s)"), 86400), (tr("heure(s)"), 3600), (tr("minute(s)"), 60)):
                if secs >= n:
                    fmt = N_("dans {n} {unit}") if delta.total_seconds() > 0 else N_("il y a {n} {unit}")
                    rel = tr(fmt, n=int(secs // n), unit=unit)
                    break
        from email.utils import format_datetime

        return "\n".join([
            tr("Entrée : {v}", v=s or tr("maintenant")),
            "",
            tr("Unix (secondes) : {v}", v=int(d.timestamp())),
            tr("Unix (millisecondes) : {v}", v=int(d.timestamp() * 1000)),
            f"ISO 8601 UTC : {utc.isoformat().replace('+00:00', 'Z')}",
            f"ISO 8601 local : {local.isoformat()}",
            tr("Heure locale : {wd} {d} {month} {y}, {t:%H:%M:%S} ({tz})", wd=tr(_JOURS[local.weekday()]), d=local.day,
               month=tr(_MOIS[local.month - 1]), y=local.year, t=local, tz=local.tzname()),
            f"RFC 2822 : {format_datetime(utc, usegmt=True)}",
            tr("Jour de l'année : {d}  •  Semaine ISO : {w}", d=local.timetuple().tm_yday, w=local.isocalendar().week),
            tr("Relatif : {v}", v=rel),
        ])


# --------------------------------------------------------------------------- générateurs


@register
class PasswordGenerator(GeneratorTool):
    sensitive = True
    id = "password"
    name = "Générateur de mots de passe"
    category = CAT
    description = "Crée des mots de passe aléatoires robustes (générateur cryptographique)."
    keywords = "mot de passe sécurité aléatoire"
    options = [
        Opt("len", "Longueur", "int", 20, minimum=4, maximum=256),
        Opt("count", "Nombre", "int", 5, minimum=1, maximum=500),
        Opt("upper", "Majuscules (A-Z)", "bool", True),
        Opt("lower", "Minuscules (a-z)", "bool", True),
        Opt("digits", "Chiffres (0-9)", "bool", True),
        Opt("symbols", "Symboles (!@#…)", "bool", True),
        Opt("ambig", "Exclure les caractères ambigus (0 O l 1 I)", "bool", False),
    ]

    def generate(self, o):
        sets = [s for flag, s in ((o["upper"], string.ascii_uppercase), (o["lower"], string.ascii_lowercase),
                                  (o["digits"], string.digits), (o["symbols"], "!@#$%^&*()-_=+[]{};:,.?/~")) if flag]
        if o["ambig"]:
            sets = ["".join(c for c in s if c not in "0Ol1I|") for s in sets]
        if not sets:
            raise ToolError(tr("cochez au moins un type de caractères."))
        alphabet = "".join(sets)
        res = []
        for _ in range(o["count"]):
            while True:
                pw = "".join(secrets.choice(alphabet) for _ in range(o["len"]))
                if o["len"] < len(sets) or all(any(c in s for c in pw) for s in sets):
                    break
            res.append(pw)
        bits = o["len"] * math.log2(len(alphabet))
        force = "faible" if bits < 50 else "correcte" if bits < 80 else "forte" if bits < 120 else tr("très forte")
        return "\n".join(res) + f"\n\n— Entropie : {bits:.0f} bits ({force})"


@register
class UuidGenerator(GeneratorTool):
    id = "uuid"
    name = "Générateur d'UUID"
    category = CAT
    description = "Génère des UUID v4 (aléatoires), v7 (triables par date) ou v1."
    keywords = "guid identifiant unique"
    options = [
        Opt("ver", "Version", "choice", 4, [(4, "v4 — aléatoire"), (7, "v7 — horodaté, triable"), (1, "v1 — horodaté (MAC)")]),
        Opt("count", "Nombre", "int", 10, minimum=1, maximum=10000),
        Opt("upper", "Majuscules", "bool", False),
        Opt("nohyph", "Sans tirets", "bool", False),
        Opt("braces", "Entre accolades {…}", "bool", False),
    ]

    @staticmethod
    def _v7() -> uuid.UUID:
        if hasattr(uuid, "uuid7"):
            return uuid.uuid7()
        ms = int(dt.datetime.now().timestamp() * 1000)
        b = bytearray(ms.to_bytes(6, "big") + secrets.token_bytes(10))
        b[6] = (b[6] & 0x0F) | 0x70
        b[8] = (b[8] & 0x3F) | 0x80
        return uuid.UUID(bytes=bytes(b))

    def generate(self, o):
        gen = {4: uuid.uuid4, 7: self._v7, 1: uuid.uuid1}[o["ver"]]
        out = []
        for _ in range(o["count"]):
            u = str(gen())
            if o["nohyph"]:
                u = u.replace("-", "")
            if o["upper"]:
                u = u.upper()
            if o["braces"]:
                u = "{" + u + "}"
            out.append(u)
        return "\n".join(out)


LOREM = ("lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et dolore "
         "magna aliqua enim ad minim veniam quis nostrud exercitation ullamco laboris nisi aliquip ex ea commodo "
         "consequat duis aute irure in reprehenderit voluptate velit esse cillum fugiat nulla pariatur excepteur sint "
         "occaecat cupidatat non proident sunt culpa qui officia deserunt mollit anim id est laborum").split()


@register
class LoremIpsum(GeneratorTool):
    id = "lorem"
    name = "Texte de remplissage (Lorem ipsum)"
    category = CAT
    description = "Génère du faux texte pour des maquettes."
    keywords = "lorem ipsum placeholder maquette faux texte"
    options = [
        Opt("unit", "Générer", "choice", "p", [("p", "Paragraphes"), ("s", "Phrases"), ("w", "Mots")]),
        Opt("n", "Nombre", "int", 3, minimum=1, maximum=1000),
        Opt("classic", "Commencer par « Lorem ipsum dolor sit amet »", "bool", True),
    ]

    def generate(self, o):
        rnd = random.Random()  # noqa: S311 (Lorem ipsum)

        def sentence():
            w = [rnd.choice(LOREM) for _ in range(rnd.randint(8, 16))]
            if rnd.random() < 0.4:
                w[rnd.randint(2, len(w) - 3)] += ","
            return " ".join(w).capitalize() + "."

        if o["unit"] == "w":
            words = [rnd.choice(LOREM) for _ in range(o["n"])]
            if o["classic"]:
                words = (LOREM[:5] + words)[: o["n"]]
            return " ".join(words)
        if o["unit"] == "s":
            s = [sentence() for _ in range(o["n"])]
            paras = [" ".join(s)]
        else:
            paras = [" ".join(sentence() for _ in range(rnd.randint(4, 7))) for _ in range(o["n"])]
        if o["classic"]:
            paras[0] = "Lorem ipsum dolor sit amet, consectetur adipiscing elit. " + paras[0].split(". ", 1)[-1]
        return "\n\n".join(paras)


# --------------------------------------------------------------------------- conversion de données


def _sniff_rows(text: str, delim: str):
    import csv
    import io

    if delim == "auto":
        try:
            dialect = csv.Sniffer().sniff(text[:5000], delimiters=",;\t|")
            delim = dialect.delimiter
        except csv.Error:
            delim = ","
    csv.field_size_limit(2**31 - 1)  # une cellule de plus de 128 Ko (texte collé, image en base64) reste lisible
    try:
        return list(csv.reader(io.StringIO(text), delimiter="\t" if delim == "\\t" else delim)), delim
    except csv.Error as e:
        raise ToolError(tr("CSV illisible : {e}", e=e))


def _scalar(v: str):
    """Convertit « 42 », « 3.5 », « true », « » en nombres / booléens / null."""
    s = v.strip()
    if s == "":
        return None
    if re.fullmatch(r"-?(0|[1-9]\d*)", s):
        return int(s)
    if re.fullmatch(r"-?\d+[.,]\d+", s):
        return float(s.replace(",", "."))
    if s.lower() in ("true", "vrai"):
        return True
    if s.lower() in ("false", "faux"):
        return False
    return v


def _flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flatten(v, key + "."))
        elif isinstance(v, list):
            out[key] = json.dumps(v, ensure_ascii=False)
        else:
            out[key] = v
    return out


@register
class DataConverter(TransformTool):
    id = "data-convert"
    name = "Convertir des données (CSV, JSON, XML)"
    category = CAT
    description = "CSV ↔ JSON, CSV ou JSON → tableau Markdown, et mise en forme de XML. Le séparateur est détecté."
    keywords = "csv json xml markdown tableau excel convertir tsv"
    options = [
        Opt("mode", "Conversion", "choice", "csv2json",
            [("csv2json", "CSV → JSON"), ("json2csv", "JSON → CSV"), ("csv2md", "CSV → tableau Markdown"),
             ("json2md", "JSON → tableau Markdown"), ("xml", "Mettre en forme du XML")]),
        Opt("delim", "Séparateur CSV", "choice", "auto", [("auto", "Détection automatique"), (",", "Virgule"),
                                                          (";", "Point-virgule"), ("\\t", "Tabulation"), ("|", "Barre |")],
            visible_if=("mode", ("csv2json", "json2csv", "csv2md"))),
        Opt("header", "La première ligne contient les noms de colonnes", "bool", True,
            visible_if=("mode", ("csv2json", "csv2md"))),
        Opt("types", "Convertir les nombres et booléens", "bool", True, visible_if=("mode", ("csv2json",))),
    ]

    def transform(self, text, o):
        import csv
        import io

        if not text.strip():
            return ""
        m = o["mode"]
        if m == "xml":
            from xml.dom import minidom
            from xml.parsers.expat import ExpatError

            try:
                pretty = minidom.parseString(text.strip().encode("utf-8")).toprettyxml(indent="  ")  # noqa: S318 (texte collé, expat sans entités externes)
            except ExpatError as e:
                raise ToolError(tr("XML invalide : {e}", e=e))
            return "\n".join(line for line in pretty.splitlines() if line.strip())
        if m in ("json2csv", "json2md"):
            try:
                data = json.loads(text)
            except json.JSONDecodeError as e:
                raise ToolError(tr("JSON invalide ligne {lineno}, colonne {colno} : {msg}", lineno=e.lineno, colno=e.colno, msg=e.msg))
            if isinstance(data, dict):
                inner = next((v for v in data.values() if isinstance(v, list)), None)
                data = inner if inner is not None else [data]
            if not isinstance(data, list):
                raise ToolError(tr("le JSON doit être une liste d'objets (ou un objet)."))
            rows = [_flatten(r) if isinstance(r, dict) else {"valeur": r} for r in data]
            cols: list[str] = []
            for r in rows:
                cols += [k for k in r if k not in cols]
            table = [cols] + [["" if r.get(c) is None else str(r.get(c)) for c in cols] for r in rows]
            if m == "json2md":
                return _markdown(table)
            buf = io.StringIO()
            delim = {"auto": ",", "\\t": "\t"}.get(o["delim"], o["delim"])
            csv.writer(buf, delimiter=delim, lineterminator="\n").writerows(table)
            return buf.getvalue()
        rows, delim = _sniff_rows(text, o["delim"])
        rows = [r for r in rows if any(c.strip() for c in r)]
        if not rows:
            return ""
        if m == "csv2md":
            return _markdown(rows if o["header"] else [[tr("Colonne {n}", n=i + 1) for i in range(len(rows[0]))]] + rows)
        if o["header"]:
            head, body = rows[0], rows[1:]
        else:
            head, body = [f"col{i + 1}" for i in range(max(map(len, rows)))], rows
        conv = _scalar if o["types"] else (lambda v: v)
        data = [{h: conv(r[i]) if i < len(r) else None for i, h in enumerate(head)} for r in body]
        return json.dumps(data, indent=2, ensure_ascii=False)


def _markdown(table: list[list[str]]) -> str:
    width = max(len(r) for r in table)
    table = [r + [""] * (width - len(r)) for r in table]
    esc = [[c.replace("|", "\\|").replace("\n", " ") for c in r] for r in table]
    sizes = [max(3, *(len(r[i]) for r in esc)) for i in range(width)]
    lines = ["| " + " | ".join(c.ljust(sizes[i]) for i, c in enumerate(r)) + " |" for r in esc]
    lines.insert(1, "| " + " | ".join("-" * s for s in sizes) + " |")
    return "\n".join(lines)
