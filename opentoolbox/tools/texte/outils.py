"""Outils texte et développement supplémentaires."""
from __future__ import annotations

import base64
import datetime as dt
import html
import ipaddress
import json
import re
import secrets
import unicodedata

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPixmap
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ...core import REGEX_SLOW, REGEX_TIMEOUT, Opt, Tool, ToolError, error, header, panel
from .. import register
from .essentiels import GeneratorTool, TransformTool
from ...i18n import N_, num, tr

CAT = "Texte et développement"


# --------------------------------------------------------------------------- encodages


@register
class HtmlEntities(TransformTool):
    id = "html-entities"
    name = "Entités HTML"
    category = CAT
    description = "Encode (&lt; &eacute; &#233;…) ou décode les entités HTML."
    keywords = "html entités échapper encoder décoder &amp;"
    options = [Opt("mode", "Mode", "choice", "enc", [("enc", "Encoder les caractères spéciaux"),
                                                    ("all", "Encoder aussi les accents (&#233;)"), ("dec", "Décoder")])]

    def transform(self, text, o):
        if o["mode"] == "dec":
            return html.unescape(text)
        s = html.escape(text, quote=True)
        if o["mode"] == "all":
            s = "".join(c if ord(c) < 128 else f"&#{ord(c)};" for c in s)
        return s


@register
class EscapeString(TransformTool):
    id = "escape"
    name = "Échapper une chaîne"
    category = CAT
    description = "Échappe ou déséchappe du texte pour JSON, JavaScript, Python, regex, shell, SQL, CSV ou XML."
    keywords = "échapper escape guillemets antislash chaîne string sql shell regex"
    options = [
        Opt("lang", "Pour", "choice", "json", [("json", "JSON / JavaScript"), ("py", "Python"), ("regex", "Expression régulière"),
                                               ("shell", "Shell (bash)"), ("sql", "SQL"), ("csv", "CSV"), ("xml", "XML")]),
        Opt("mode", "Mode", "choice", "esc", [("esc", "Échapper"), ("unesc", "Déséchapper")]),
    ]

    def transform(self, text, o):
        lang, esc = o["lang"], o["mode"] == "esc"
        if lang == "json":
            if esc:
                return json.dumps(text, ensure_ascii=False)
            t = text.strip()
            try:
                return json.loads(t if t.startswith('"') else f'"{t}"')
            except json.JSONDecodeError as e:
                raise ToolError(tr("chaîne JSON invalide : {msg}", msg=e.msg))
        if lang == "py":
            if esc:
                return repr(text)
            import ast

            try:
                v = ast.literal_eval(text.strip())
            except (ValueError, SyntaxError) as e:
                raise ToolError(tr("chaîne Python invalide : {e}", e=e))
            if not isinstance(v, (str, bytes)):
                raise ToolError(tr("ce n'est pas une chaîne Python."))
            return v if isinstance(v, str) else v.decode("utf-8", "replace")
        if lang == "regex":
            return re.escape(text) if esc else re.sub(r"\\(.)", r"\1", text)
        if lang == "shell":
            if esc:
                import shlex

                return shlex.quote(text)
            import shlex

            try:
                return " ".join(shlex.split(text))
            except ValueError as e:
                raise ToolError(str(e))
        if lang == "sql":
            return "'" + text.replace("'", "''") + "'" if esc else text.strip().strip("'").replace("''", "'")
        if lang == "csv":
            if esc:
                return '"' + text.replace('"', '""') + '"' if any(c in text for c in ',;"\n') else text
            t = text.strip()
            return t[1:-1].replace('""', '"') if t.startswith('"') and t.endswith('"') else t
        if lang == "xml":
            from xml.sax.saxutils import escape, unescape

            ent = {'"': "&quot;", "'": "&apos;"}
            return escape(text, ent) if esc else unescape(text, {v: k for k, v in ent.items()})
        return text


@register
class Slugify(TransformTool):
    id = "slug"
    name = "Créer un slug d'URL"
    category = CAT
    description = "Transforme un titre en adresse web propre : « Été 2026 : nos idées ! » → ete-2026-nos-idees."
    keywords = "slug url permalien seo nom fichier propre"
    options = [
        Opt("sep", "Séparateur", "choice", "-", [("-", "tiret -"), ("_", "souligné _"), (".", "point .")]),
        Opt("lower", "Minuscules", "bool", True),
        Opt("max", "Longueur maximale", "int", 80, minimum=0, maximum=500, help="0 = illimitée"),
    ]

    def transform(self, text, o):
        out = []
        for line in text.splitlines():
            s = unicodedata.normalize("NFKD", line.replace("œ", "oe").replace("Œ", "OE").replace("æ", "ae").replace("ß", "ss"))
            s = s.encode("ascii", "ignore").decode()
            s = re.sub(r"[^A-Za-z0-9]+", o["sep"], s).strip(o["sep"])
            if o["lower"]:
                s = s.lower()
            if o["max"] and len(s) > o["max"]:
                s = s[: o["max"]].rsplit(o["sep"], 1)[0] if o["sep"] in s[: o["max"]] else s[: o["max"]]
            out.append(s)
        return "\n".join(out)


MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..",
    "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...",
    "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--", "?": "..--..", "'": ".----.", "!": "-.-.--",
    "/": "-..-.", "(": "-.--.", ")": "-.--.-", "&": ".-...", ":": "---...", ";": "-.-.-.", "=": "-...-",
    "+": ".-.-.", "-": "-....-", "_": "..--.-", '"': ".-..-.", "$": "...-..-", "@": ".--.-.", "É": "..-..",
}
MORSE_REV = {v: k for k, v in MORSE.items()}


@register
class Morse(TransformTool):
    id = "morse"
    name = "Code Morse"
    category = CAT
    description = "Traduit du texte en morse (· —) et inversement. Le sens est détecté automatiquement."
    keywords = "morse code télégraphe sos signal"
    options = [Opt("mode", "Sens", "choice", "auto", [("auto", "Automatique"), ("enc", "Texte → morse"), ("dec", "Morse → texte")])]

    def transform(self, text, o):
        mode = o["mode"]
        if mode == "auto":
            mode = "dec" if text.strip() and set(text.strip()) <= set(".-/ _·—\n") else "enc"
        if mode == "enc":
            words = []
            for w in unicodedata.normalize("NFC", text.upper()).split():
                letters = []
                for c in w:
                    if c not in MORSE:
                        c = unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode() or "?"
                    letters.append(MORSE.get(c[:1], "..--.."))
                words.append(" ".join(letters))
            return " / ".join(words)
        t = text.replace("·", ".").replace("—", "-").replace("_", "-")
        return " ".join("".join(MORSE_REV.get(c, "�") for c in w.split()) for w in re.split(r"\s*/\s*|\s{3,}", t.strip()))


@register
class Ciphers(TransformTool):
    id = "cipher"
    name = "Chiffres classiques (César, ROT13, Vigenère)"
    category = CAT
    description = "Codes secrets classiques : ROT13, César (décalage), Vigenère (clé), Atbash, Rail Fence (zigzag). Pour jouer ou les énigmes."
    keywords = "césar rot13 vigenère atbash rail fence zigzag code secret énigme chiffrement escape game"
    options = [
        Opt("algo", "Méthode", "choice", "rot13", [("rot13", "ROT13"), ("caesar", "César"), ("vigenere", "Vigenère"),
                                                   ("atbash", "Atbash (alphabet inversé)"),
                                                   ("railfence", "Rail Fence (zigzag)")]),
        Opt("shift", "Décalage", "int", 3, minimum=-25, maximum=25, visible_if=("algo", ("caesar",))),
        Opt("key", "Clé", "str", "CLE", visible_if=("algo", ("vigenere",))),
        Opt("rails", "Nombre de rails", "int", 3, minimum=2, maximum=20, visible_if=("algo", ("railfence",))),
        Opt("dec", "Déchiffrer", "bool", False, visible_if=("algo", ("caesar", "vigenere", "railfence"))),
    ]

    @staticmethod
    def shift_char(c: str, k: int) -> str:
        for base in ("A", "a"):
            o = ord(base)
            if o <= ord(c) < o + 26:
                return chr((ord(c) - o + k) % 26 + o)
        return c

    def transform(self, text, o):
        text = "".join(c if c.isascii() else (unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode() or c)
                       for c in text)
        a = o["algo"]
        if a == "rot13":
            return "".join(self.shift_char(c, 13) for c in text)
        if a == "caesar":
            k = -o["shift"] if o["dec"] else o["shift"]
            return "".join(self.shift_char(c, k) for c in text)
        if a == "atbash":
            return "".join(chr(155 - ord(c)) if "A" <= c <= "Z" else chr(219 - ord(c)) if "a" <= c <= "z" else c
                           for c in text)
        if a == "railfence":
            return rail_fence(text, o["rails"], o["dec"])
        key = [ord(c) - 65 for c in o["key"].upper() if "A" <= c <= "Z"]
        if not key:
            raise ToolError(tr("la clé doit contenir des lettres."))
        res, i = [], 0
        for c in text:
            if c.isalpha():
                k = key[i % len(key)]
                res.append(self.shift_char(c, -k if o["dec"] else k))
                i += 1
            else:
                res.append(c)
        return "".join(res)


def rail_fence(text: str, rails: int, decrypt: bool = False) -> str:
    """Écrit le texte en zigzag sur plusieurs lignes puis lit ligne par ligne (ou l'inverse pour déchiffrer)."""
    if rails < 2 or len(text) <= rails:
        return text
    cycle = 2 * (rails - 1)
    row_of = [min(i % cycle, cycle - i % cycle) for i in range(len(text))]
    order = sorted(range(len(text)), key=lambda i: (row_of[i], i))  # position d'origine de chaque lettre chiffrée
    if not decrypt:
        return "".join(text[i] for i in order)
    out = [""] * len(text)
    for c, i in zip(text, order):
        out[i] = c
    return "".join(out)


# --------------------------------------------------------------------------- nombres

ROMAN = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"),
         (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def to_roman(n: int) -> str:
    if not 0 < n < 4000:
        raise ToolError(tr("les chiffres romains vont de 1 à 3999."))
    out = []
    for v, s in ROMAN:
        while n >= v:
            out.append(s)
            n -= v
    return "".join(out)


def from_roman(s: str) -> int:
    s = s.upper().strip()
    if not re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", s) or not s:
        raise ToolError(tr("chiffre romain invalide : {s}", s=s))
    vals = {"M": 1000, "D": 500, "C": 100, "L": 50, "X": 10, "V": 5, "I": 1}
    total = 0
    for i, c in enumerate(s):
        v = vals[c]
        total += -v if i + 1 < len(s) and vals[s[i + 1]] > v else v
    return total


@register
class RomanNumerals(TransformTool):
    id = "roman"
    name = "Chiffres romains"
    category = CAT
    description = "Convertit des nombres en chiffres romains (2026 → MMXXVI) et inversement, une valeur par ligne."
    keywords = "romain chiffres romains mmxxvi siècle"
    monospace = False

    def transform(self, text, o):
        out = []
        for line in text.splitlines():
            t = line.strip()
            try:
                if not t:
                    out.append("")
                elif t.isdecimal():
                    out.append(to_roman(int(t)))
                else:
                    out.append(str(from_roman(t)))
            except ToolError as e:
                out.append(f"⚠ {e}")
        return "\n".join(out)


@register
class NumberBases(TransformTool):
    id = "bases"
    name = "Bases numériques (binaire, hexa…)"
    category = CAT
    description = "Convertit un nombre entre décimal, hexadécimal, binaire, octal et base 36 ; ou du texte en binaire/hexa."
    keywords = "binaire hexadécimal octal décimal base conversion bits octets ascii"
    options = [Opt("mode", "Entrée", "choice", "auto", [("auto", "Nombre (préfixe 0x, 0b, 0o reconnu)"), ("dec", "Décimal"),
                                                       ("hex", "Hexadécimal"), ("bin", "Binaire"), ("oct", "Octal"),
                                                       ("text", "Texte → binaire / hexa"), ("frombin", "Binaire / hexa → texte")])]

    def transform(self, text, o):
        t = text.strip()
        if not t:
            return ""
        m = o["mode"]
        if m == "text":
            b = t.encode("utf-8")
            return (tr("Binaire :\n") + " ".join(f"{x:08b}" for x in b) + tr("\n\nHexadécimal :\n") + " ".join(f"{x:02x}" for x in b)
                    + tr("\n\nDécimal :\n") + " ".join(str(x) for x in b))
        if m == "frombin":
            clean = t.replace("0x", "").replace(",", " ")
            parts = clean.split()
            try:
                if all(set(p) <= {"0", "1"} for p in parts) and all(len(p) % 8 == 0 for p in parts):
                    bits = "".join(parts)
                    data = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
                else:
                    data = bytes.fromhex("".join(parts))
            except ValueError:
                raise ToolError(tr("saisissez des octets en binaire (01000001) ou en hexadécimal (41 42)."))
            return data.decode("utf-8", "replace")
        out = []
        for line in t.splitlines():
            s = line.strip().replace(" ", "").replace("_", "")
            if not s:
                continue
            neg = s.startswith("-")
            s = s.lstrip("-")
            base = {"dec": 10, "hex": 16, "bin": 2, "oct": 8}.get(m, 0)
            try:
                n = int(s, base) if base else int(s, 0) if not s.isdecimal() or len(s) == 1 else int(s)
            except ValueError:
                raise ToolError(tr("nombre invalide : {strip}", strip=line.strip()))
            n = -n if neg else n
            a = abs(n)
            sign = "-" if n < 0 else ""
            b36 = ""
            x = a
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            while True:
                x, r = divmod(x, 36)
                b36 = digits[r] + b36
                if not x:
                    break
            binary = f"{a:b}"
            grouped = " ".join(reversed([binary[max(0, i - 4):i] for i in range(len(binary), 0, -4)]))
            out.append(tr("Décimal       {dec}\nHexadécimal   {sign}0x{a:X}\nBinaire       {sign}{grouped}\nOctal         {sign}0o{a:o}\nBase 36       {sign}{b36}\nBits          {bit_length}", dec=num(f"{n:,}"), sign=sign, a=a, grouped=grouped, b36=b36, bit_length=a.bit_length()))
        return "\n\n".join(out)


UNITS_FR = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze",
            "treize", "quatorze", "quinze", "seize"]
TENS_FR = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _below_100(n: int) -> str:
    if n <= 16:
        return UNITS_FR[n]
    if n < 20:
        return "dix-" + UNITS_FR[n - 10]
    t, u = divmod(n, 10)
    if t in (7, 9):
        base = "soixante" if t == 7 else "quatre-vingt"
        rest = n - (60 if t == 7 else 80)
        sep = " et " if rest == 11 and t == 7 else "-"
        return base + sep + _below_100(rest)
    if t == 8:
        return "quatre-vingts" if u == 0 else "quatre-vingt-" + UNITS_FR[u]
    if u == 0:
        return TENS_FR[t]
    return TENS_FR[t] + (tr(" et un") if u == 1 else "-" + UNITS_FR[u])


def _below_1000(n: int) -> str:
    h, r = divmod(n, 100)
    if not h:
        return _below_100(r)
    head = "cent" if h == 1 else UNITS_FR[h] + " cent" + ("s" if r == 0 else "")
    return head if r == 0 else head + " " + _below_100(r)


def number_to_words(n: int) -> str:
    if n == 0:
        return tr("zéro")
    if n < 0:
        return "moins " + number_to_words(-n)
    parts = []
    for value, sing, plur in ((10 ** 12, "billion", "billions"), (10 ** 9, "milliard", "milliards"),
                              (10 ** 6, "million", "millions")):
        q, n = divmod(n, value)
        if q:
            parts.append(f"{number_to_words(q)} {sing if q == 1 else plur}")
    q, n = divmod(n, 1000)
    if q:
        w = _below_1000(q)
        if w.endswith(("cents", "vingts")):  # « cent » et « vingt » restent invariables devant « mille »
            w = w[:-1]
        parts.append("mille" if q == 1 else w + " mille")
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


@register
class NumberToWords(TransformTool):
    id = "number-words"
    name = "Nombre en toutes lettres"
    category = CAT
    description = "Écrit un nombre ou un montant en lettres (chèques, factures, contrats) : 1 280,50 € → mille deux cent quatre-vingts euros…"
    keywords = "lettres chèque montant écrire nombre toutes lettres facture"
    monospace = False
    options = [Opt("mode", "Type", "choice", "eur", [("eur", "Montant en euros"), ("num", "Nombre")]),
               Opt("cap", "Majuscule au début", "bool", True)]

    def transform(self, text, o):
        out = []
        for line in text.splitlines():
            t = re.sub(r"[\s €]", "", line).replace(",", ".")
            if not t:
                out.append("")
                continue
            if not re.fullmatch(r"-?\d+(\.\d+)?", t):
                raise ToolError(tr("nombre invalide : {strip}", strip=line.strip()))
            neg = t.startswith("-")
            ent, _, dec = t.lstrip("-").partition(".")
            n = int(ent)
            if o["mode"] == "eur":
                cents = int((dec + "00")[:2]) if dec else 0
                euro = "euro" if abs(n) <= 1 else "euros"
                w = number_to_words(n)
                if n and n % 1_000_000 == 0:
                    w += " d'"
                    s = f"{w}{euro}"
                else:
                    s = f"{w} {euro}"
                if cents:
                    s += tr(" et {number_to_words_cents} centime{v}", number_to_words_cents=number_to_words(cents), v='s' if cents > 1 else '')
            else:
                s = number_to_words(n)
                if dec:
                    s += " virgule " + (" ".join(number_to_words(int(c)) for c in dec) if dec.startswith("0")
                                        else number_to_words(int(dec)))
            if neg and (n or dec.strip("0")):  # signe gardé aussi entre -1 et 0 (« moins zéro euro et cinquante… »)
                s = "moins " + s
            out.append(s[:1].upper() + s[1:] if o["cap"] else s)
        return "\n".join(out)


# --------------------------------------------------------------------------- formats de données


@register
class YamlJson(TransformTool):
    id = "yaml-json"
    name = "YAML / TOML ↔ JSON"
    category = CAT
    description = "Convertit YAML → JSON, JSON → YAML et TOML → JSON. Pratique pour Docker Compose, Kubernetes, CI…"
    keywords = "yaml yml toml json convertir docker compose kubernetes configuration"
    options = [Opt("mode", "Conversion", "choice", "y2j", [("y2j", "YAML → JSON"), ("j2y", "JSON → YAML"),
                                                           ("t2j", "TOML → JSON"), ("y2y", "Valider / reformater du YAML")])]

    def transform(self, text, o):
        import yaml

        if not text.strip():
            return ""
        m = o["mode"]
        try:
            if m in ("y2j", "y2y"):
                docs = [d for d in yaml.safe_load_all(text)]
                data = docs[0] if len(docs) == 1 else docs
                if m == "y2y":
                    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)
                return json.dumps(data, indent=2, ensure_ascii=False, default=str)
            if m == "t2j":
                import tomllib

                return json.dumps(tomllib.loads(text), indent=2, ensure_ascii=False, default=str)
            return yaml.safe_dump(json.loads(text), allow_unicode=True, sort_keys=False, default_flow_style=False)
        except yaml.YAMLError as e:
            raise ToolError(tr("YAML invalide : {e}", e=e))
        except json.JSONDecodeError as e:
            raise ToolError(tr("JSON invalide ligne {lineno}, colonne {colno} : {msg}", lineno=e.lineno, colno=e.colno, msg=e.msg))
        except ValueError as e:
            raise ToolError(tr("TOML invalide : {e}", e=e))


SQL_KW = ["SELECT", "FROM", "WHERE", "AND", "OR", "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "OFFSET", "INSERT INTO",
          "VALUES", "UPDATE", "SET", "DELETE FROM", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "FULL JOIN", "CROSS JOIN",
          "JOIN", "ON", "UNION ALL", "UNION", "WITH", "AS", "CASE", "WHEN", "THEN", "ELSE", "END", "IN", "NOT", "NULL",
          "IS", "LIKE", "BETWEEN", "DISTINCT", "CREATE TABLE", "ALTER TABLE", "DROP TABLE", "PRIMARY KEY", "RETURNING",
          "EXISTS", "ASC", "DESC", "COUNT", "SUM", "AVG", "MIN", "MAX"]
SQL_BREAK = ["SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "OFFSET", "INSERT INTO", "VALUES",
             "UPDATE", "SET", "DELETE FROM", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "FULL JOIN", "CROSS JOIN", "JOIN",
             "UNION ALL", "UNION", "WITH", "RETURNING"]


@register
class SqlFormatter(TransformTool):
    id = "sql"
    name = "Formateur SQL"
    category = CAT
    description = "Met en forme une requête SQL sur plusieurs lignes, mots-clés en majuscules ; ou la compacte sur une ligne."
    keywords = "sql requête formater beautify indenter base de données"
    options = [Opt("mode", "Mode", "choice", "pretty", [("pretty", "Mettre en forme"), ("min", "Sur une ligne")]),
               Opt("upper", "Mots-clés en majuscules", "bool", True)]

    def transform(self, text, o):
        if not text.strip():
            return ""
        # les chaînes, identifiants entre guillemets et commentaires ne sont jamais modifiés
        tokens = re.split(r"('(?:''|[^'])*'|\"[^\"]*\"|`[^`]*`|--[^\n]*|/\*.*?\*/)", text, flags=re.S)
        kws = sorted(SQL_KW, key=len, reverse=True)
        brk = sorted(SQL_BREAK, key=len, reverse=True)
        out = []
        for k, tok in enumerate(tokens):
            if k % 2:
                out.append(tok + ("\n" if tok.startswith("--") else ""))
                continue
            t = re.sub(r"\s+", " ", tok)
            if o["upper"]:
                for kw in kws:
                    t = re.sub(r"\b" + kw.replace(" ", r"\s+") + r"\b", kw, t, flags=re.I)
            if o["mode"] == "pretty":
                # une seule passe : « LEFT JOIN » est reconnu avant « JOIN », sans redécouper
                alt = "|".join(kw.replace(" ", r"\s+") for kw in brk)
                t = re.sub(r"\s*\b(" + alt + r")\b\s*", lambda m: "\n" + " ".join(m.group(1).split()) + "\n  ", t,
                           flags=re.I)
                t = re.sub(r"\s+\b(AND|OR)\b\s+", r"\n  \1 ", t, flags=re.I)
                t = re.sub(r",\s*", ",\n  ", t)
                t = re.sub(r"\s*;\s*", ";\n\n", t)
            out.append(t)
        res = "".join(out)
        if o["mode"] != "pretty":
            return re.sub(r"\s+", " ", res).strip()
        # « LEFT JOIN\n  t » → « LEFT JOIN t » ; « INNER\nJOIN » déjà regroupés par les motifs longs
        res = re.sub(r"\b(JOIN|FROM|UPDATE|INTO|DELETE FROM)\n  ", r"\1 ", res)
        lines = [line.rstrip() for line in res.splitlines()]
        res = "\n".join(lines).strip()
        return re.sub(r"\n{3,}", "\n\n", re.sub(r"\n(?:[ ]*\n)+(?=[ A-Z])", "\n", res))


# --------------------------------------------------------------------------- analyse de texte

PATTERNS = {
    "email": r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+",  # début ancré : temps linéaire sur un long mot
    "url": r"https?://[^\s<>\"')\]]+",
    "phone": r"(?<![\w+])(?:(?:(?:\+|00)33[\s.-]?|0)[1-9](?:[\s.-]?\d{2}){4}|\+\d{1,3}[\s.-]?\d(?:[\s.-]?\d{2,4}){2,5})(?!\d)",
    "ipv4": r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b",
    "number": r"-?\d+(?:[.,]\d+)?",
    "hashtag": r"(?<!\w)#\w+",
    "mention": r"(?<!\w)@\w+",
    "date": r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b",
    "iban": r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b",
}


@register
class ExtractData(TransformTool):
    id = "extract"
    name = "Extraire e-mails, liens, téléphones…"
    category = CAT
    description = "Retrouve dans un texte toutes les adresses e-mail, URL, numéros de téléphone, IP, dates, hashtags…"
    keywords = "extraire email adresse lien url téléphone ip hashtag récupérer liste"
    options = [
        Opt("what", "Extraire", "choice", "email", [("email", "Adresses e-mail"), ("url", "Liens (URL)"),
                                                    ("phone", "Numéros de téléphone"), ("ipv4", "Adresses IP"),
                                                    ("date", "Dates"), ("number", "Nombres"), ("hashtag", "Hashtags"),
                                                    ("mention", "Mentions @"), ("iban", "IBAN")]),
        Opt("unique", "Sans doublons", "bool", True),
        Opt("sort", "Trier", "bool", False),
    ]

    def transform(self, text, o):
        found = re.findall(PATTERNS[o["what"]], text)
        if o["what"] == "url":
            found = [u.rstrip(".,;:!?") for u in found]
        if o["unique"]:
            seen = set()
            found = [x for x in found if not (x.lower() in seen or seen.add(x.lower()))]
        if o["sort"]:
            found.sort(key=str.lower)
        return "\n".join(found)


@register
class FindReplace(TransformTool):
    id = "find-replace"
    name = "Rechercher et remplacer"
    category = CAT
    description = "Remplace un mot ou un motif dans tout un texte, avec ou sans expressions régulières."
    keywords = "rechercher remplacer substituer regex texte modifier"
    options = [
        Opt("find", "Rechercher", "str", ""),
        Opt("repl", "Remplacer par", "str", "", help="Avec les regex : \\1, \\2… pour les groupes ; \\n pour un retour à la ligne"),
        Opt("regex", "Expression régulière", "bool", False),
        Opt("case", "Respecter la casse", "bool", False),
        Opt("word", "Mots entiers seulement", "bool", False),
    ]

    def transform(self, text, o):
        if not o["find"]:
            return text
        pat = o["find"] if o["regex"] else re.escape(o["find"])
        if o["word"]:
            pat = rf"\b(?:{pat})\b"
        import regex

        try:
            rx = regex.compile(pat, 0 if o["case"] else regex.I)
        except regex.error as e:
            raise ToolError(tr("expression invalide : {e}", e=e))
        repl = o["repl"].replace("\\n", "\n").replace("\\t", "\t")
        try:
            res, n = rx.subn(repl if o["regex"] else repl.replace("\\", "\\\\"), text, timeout=REGEX_TIMEOUT)
        except (regex.error, IndexError) as e:
            raise ToolError(tr("remplacement invalide : {e}", e=e))
        except TimeoutError:
            raise ToolError(tr(REGEX_SLOW)) from None
        return res


NATO = {"A": "Alpha", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo", "F": "Foxtrot", "G": "Golf", "H": "Hotel",
        "I": "India", "J": "Juliett", "K": "Kilo", "L": "Lima", "M": "Mike", "N": "November", "O": "Oscar", "P": "Papa",
        "Q": "Quebec", "R": "Romeo", "S": "Sierra", "T": "Tango", "U": "Uniform", "V": "Victor", "W": "Whiskey",
        "X": "X-ray", "Y": "Yankee", "Z": "Zulu"}
FR_SPELL = {"A": "Anatole", "B": "Berthe", "C": "Célestin", "D": "Désiré", "E": "Eugène", "F": "François",
            "G": "Gaston", "H": "Henri", "I": "Irma", "J": "Joseph", "K": "Kléber", "L": "Louis", "M": "Marcel",
            "N": "Nicolas", "O": "Oscar", "P": "Pierre", "Q": "Quintal", "R": "Raoul", "S": "Suzanne", "T": "Thérèse",
            "U": "Ursule", "V": "Victor", "W": "William", "X": "Xavier", "Y": "Yvonne", "Z": "Zoé"}
DIGITS_FR = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf"]


@register
class Spell(TransformTool):
    id = "spell"
    name = "Épeler (alphabet radio)"
    category = CAT
    description = "Épelle un nom, une référence ou un code au téléphone : A comme Anatole, ou Alpha Bravo Charlie (OTAN)."
    keywords = "épeler alphabet otan nato radio téléphone anatole berthe"
    monospace = False
    options = [Opt("alpha", "Alphabet", "choice", "fr", [("fr", "Français (Anatole, Berthe…)"), ("nato", "International (Alpha, Bravo…)")])]

    def transform(self, text, o):
        table = FR_SPELL if o["alpha"] == "fr" else NATO
        out = []
        for c in text.strip():
            base = unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode().upper()
            if base in table:
                accent = "" if c.upper() == base else f" ({c})"
                out.append(f"{c.upper()}{accent} comme {table[base]}" if o["alpha"] == "fr" else f"{table[base]}{accent}")
            elif c.isdecimal():
                out.append(f"{c} ({DIGITS_FR[int(c)]})")
            elif c == " ":
                out.append("— espace —")
            elif c.strip():
                out.append({"-": "tiret", "_": "tiret bas", ".": "point", "@": "arobase", "/": "barre oblique",
                            "'": "apostrophe"}.get(c, c))
        return "\n".join(out)


STYLES = {
    "bold": ("𝐀", "𝐚", "𝟎"), "italic": ("𝐴", "𝑎", None), "bolditalic": ("𝑨", "𝒂", None), "script": ("𝓐", "𝓪", None),
    "fraktur": ("𝔄", "𝔞", None), "double": ("𝔸", "𝕒", "𝟘"), "sans": ("𝖠", "𝖺", "𝟢"), "sansbold": ("𝗔", "𝗮", "𝟬"),
    "mono": ("𝙰", "𝚊", "𝟶"),
}
FRAKTUR_FIX = {"C": "ℭ", "H": "ℌ", "I": "ℑ", "R": "ℜ", "Z": "ℨ"}
DOUBLE_FIX = {"C": "ℂ", "H": "ℍ", "N": "ℕ", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "Z": "ℤ"}
ITALIC_FIX = {"h": "ℎ"}
UPSIDE = dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,!?'\"()[]{}<>_&",
                  "ɐqɔpǝɟƃɥᴉɾʞlɯuodbɹsʇnʌʍxʎz∀ꓭƆᗡƎℲ⅁HIſꓘ⅂WNOԀΌᴚS⊥∩ΛMX⅄Z0ƖᄅƐㄣϛ9ㄥ86˙'¡¿,„)(][}{><‾⅋"))


@register
class FancyText(TransformTool):
    id = "fancy-text"
    name = "Texte stylé (réseaux sociaux)"
    category = CAT
    description = "𝐆𝐫𝐚𝐬, 𝘪𝘵𝘢𝘭𝘪𝘲𝘶𝘦, 𝓬𝓪𝓵𝓵𝓲𝓰𝓻𝓪𝓹𝓱𝓲𝓮, 𝕕𝕠𝕦𝕓𝕝𝕖, b̶a̶r̶r̶é̶, ʇuǝʌuᴉ… à coller dans une bio Instagram, LinkedIn, un pseudo."
    keywords = "gras italique police stylé instagram bio linkedin unicode barré souligné"
    monospace = False
    options = [Opt("style", "Style", "choice", "bold", [
        ("bold", "Gras"), ("italic", "Italique"), ("bolditalic", "Gras italique"), ("script", "Calligraphie"),
        ("fraktur", "Gothique"), ("double", "Double barre"), ("sans", "Sans serif"), ("sansbold", "Sans serif gras"),
        ("mono", "Machine à écrire"), ("strike", "Barré"), ("under", "Souligné"), ("bubble", "Bulles ⓐⓑ"),
        ("wide", "Ｌａｒｇｅ"), ("small", "Petites capitales"), ("upside", "À l'envers")])]

    def transform(self, text, o):
        st = o["style"]
        if st == "strike":
            return "".join(c + "̶" if not c.isspace() else c for c in text)
        if st == "under":
            return "".join(c + "̲" if not c.isspace() else c for c in text)
        if st == "upside":
            return "".join(UPSIDE.get(c, c) for c in reversed(text))
        if st == "wide":
            return "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else ("　" if c == " " else c) for c in text)
        if st == "bubble":
            def bub(c):
                if "a" <= c <= "z":
                    return chr(0x24D0 + ord(c) - 97)
                if "A" <= c <= "Z":
                    return chr(0x24B6 + ord(c) - 65)
                if "1" <= c <= "9":
                    return chr(0x2460 + ord(c) - 49)
                return "⓪" if c == "0" else c
            return "".join(bub(c) for c in text)
        if st == "small":
            sc = dict(zip("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢ"))
            return "".join(sc.get(c.lower(), c) for c in text)
        up, low, dig = STYLES[st]
        out = []
        for c in text:
            base = unicodedata.normalize("NFD", c)
            ch, marks = base[:1], base[1:]
            if "A" <= ch <= "Z":
                fix = (FRAKTUR_FIX if st == "fraktur" else DOUBLE_FIX if st == "double" else {}).get(ch)
                r = fix or chr(ord(up) + ord(ch) - 65)
            elif "a" <= ch <= "z":
                fix = ITALIC_FIX.get(ch) if st == "italic" else None
                r = fix or chr(ord(low) + ord(ch) - 97)
            elif dig and "0" <= ch <= "9":
                r = chr(ord(dig) + ord(ch) - 48)
            else:
                out.append(c)
                continue
            out.append(r + marks)
        return "".join(out)


# --------------------------------------------------------------------------- administration système / réseau


@register
class ChmodCalc(TransformTool):
    id = "chmod"
    name = "Calculateur de permissions (chmod)"
    category = CAT
    description = "Traduit des permissions Unix : 755 ↔ rwxr-xr-x, avec l'explication pour le propriétaire, le groupe et les autres."
    keywords = "chmod permissions unix linux droits rwx 755 644 octal"
    placeholder = "755, 0644, rwxr-x--- ou -rw-r--r--"
    monospace = True

    def transform(self, text, o):
        t = text.strip()
        if not t:
            return ""
        special = 0
        if re.fullmatch(r"[0-7]{3,4}", t):
            v = int(t, 8)
            special, v = v >> 9, v & 0o777
        else:
            s = t[-9:] if len(t) >= 9 else ""
            if not re.fullmatch(r"[r-][w-][xsS-][r-][w-][xsS-][r-][w-][xtT-]", s):
                raise ToolError(tr("saisissez 3-4 chiffres octaux (755) ou 9 caractères rwx (rwxr-xr-x)."))
            v = 0
            for i, c in enumerate(s):
                if c not in "-ST":
                    v |= 1 << (8 - i)
            special = (4 if s[2] in "sS" else 0) | (2 if s[5] in "sS" else 0) | (1 if s[8] in "tT" else 0)
        sym = ""
        for k in range(3):
            bits = (v >> (6 - 3 * k)) & 7
            x = "x" if bits & 1 else "-"
            if special & (4 >> k):
                x = ("s" if k < 2 else "t") if bits & 1 else ("S" if k < 2 else "T")
            sym += ("r" if bits & 4 else "-") + ("w" if bits & 2 else "-") + x
        who = [tr("Propriétaire"), tr("Groupe"), tr("Autres")]
        lines = [f"Octal       {special or ''}{v:03o}", tr("Symbolique  {sym}", sym=sym), tr("Commande    chmod {v}{v2:03o} fichier", v=special or '', v2=v), ""]
        for k in range(3):
            bits = (v >> (6 - 3 * k)) & 7
            rights = [n for b, n in ((4, tr("lire")), (2, tr("écrire")), (1, tr("exécuter / ouvrir le dossier"))) if bits & b]
            lines.append(f"{who[k]:<13}{', '.join(rights) or tr('aucun droit')}")
        for b, n in ((4, tr("setuid : s'exécute avec les droits du propriétaire")), (2, tr("setgid : droits du groupe")),
                     (1, tr("sticky bit : seul le propriétaire peut supprimer ses fichiers"))):
            if special & b:
                lines.append(tr("Spécial      {n}", n=n))
        return "\n".join(lines)


@register
class SubnetCalc(TransformTool):
    id = "subnet"
    name = "Calculateur de sous-réseau (CIDR)"
    category = CAT
    description = "Plage d'adresses, masque, passerelle, broadcast et nombre d'hôtes d'un réseau : 192.168.1.0/24, IPv4 ou IPv6."
    keywords = "cidr sous-réseau masque ip réseau subnet netmask broadcast ipv4 ipv6"
    placeholder = "192.168.1.10/24  ou  10.0.0.0 255.255.0.0  ou  2001:db8::/48"

    def transform(self, text, o):
        out = []
        for line in text.splitlines():
            t = line.strip()
            if not t:
                continue
            parts = t.split()
            spec = f"{parts[0]}/{parts[1]}" if len(parts) == 2 else parts[0]
            if "/" not in spec:
                spec += "/32" if ":" not in spec else "/128"
            try:
                iface = ipaddress.ip_interface(spec)
            except ValueError as e:
                raise ToolError(f"{t} : {e}")
            net = iface.network
            lines = [tr("Adresse          {ip}", ip=iface.ip), tr("Réseau           {with_prefixlen}", with_prefixlen=net.with_prefixlen)]
            if net.version == 4:
                hosts = net.num_addresses - 2 if net.prefixlen < 31 else net.num_addresses
                first = net.network_address + (1 if net.prefixlen < 31 else 0)
                last = net.broadcast_address - (1 if net.prefixlen < 31 else 0)
                lines += [tr("Masque           {netmask}", netmask=net.netmask), tr("Masque inverse   {hostmask}", hostmask=net.hostmask),
                          f"Broadcast        {net.broadcast_address}", tr("Première adresse {first}", first=first),
                          tr("Dernière adresse {last}", last=last), tr("Hôtes utilisables {hosts}", hosts=num(f"{hosts:,}"))]
                b = ".".join(f"{int(x):08b}" for x in str(net.netmask).split("."))
                lines.append(tr("Masque binaire   {b}", b=b))
            else:
                lines += [tr("Première adresse {network_address}", network_address=net.network_address), tr("Dernière adresse {net}", net=net[-1]),
                          tr("Adresses         {n}", n=num(f"{net.num_addresses:,}"))]
            kind = (tr("privée") if iface.ip.is_private else tr("publique")) + (" (loopback)" if iface.ip.is_loopback else "") + \
                   (tr(" (lien local)") if iface.ip.is_link_local else "") + (" (multicast)" if iface.ip.is_multicast else "")
            lines.append(tr("Type             adresse {kind}", kind=kind))
            out.append("\n".join(lines))
        return "\n\n".join(out)


HTTP_CODES = {
    100: N_("Continue"), 101: N_("Changement de protocole"), 200: "OK", 201: N_("Créé"), 202: N_("Accepté"), 204: N_("Pas de contenu"),
    206: N_("Contenu partiel"), 301: N_("Déplacé définitivement"), 302: N_("Trouvé (redirection temporaire)"), 303: N_("Voir ailleurs"),
    304: N_("Non modifié (cache)"), 307: N_("Redirection temporaire"), 308: N_("Redirection permanente"),
    400: N_("Requête incorrecte"), 401: N_("Non authentifié"), 402: N_("Paiement requis"), 403: N_("Interdit"), 404: N_("Introuvable"),
    405: N_("Méthode non autorisée"), 406: N_("Non acceptable"), 408: N_("Délai de requête dépassé"), 409: N_("Conflit"),
    410: N_("Supprimé définitivement"), 411: N_("Longueur requise"), 412: N_("Précondition échouée"), 413: N_("Contenu trop volumineux"),
    414: N_("URI trop longue"), 415: N_("Type de média non supporté"), 416: N_("Plage non satisfaisable"), 418: N_("Je suis une théière"),
    422: N_("Entité non traitable"), 425: N_("Trop tôt"), 426: N_("Mise à niveau requise"), 428: N_("Précondition requise"),
    429: N_("Trop de requêtes"), 431: N_("En-têtes trop grands"), 451: N_("Indisponible pour raisons légales"),
    500: N_("Erreur interne du serveur"), 501: N_("Non implémenté"), 502: N_("Mauvaise passerelle"), 503: N_("Service indisponible"),
    504: N_("Délai de passerelle dépassé"), 505: N_("Version HTTP non supportée"), 507: N_("Stockage insuffisant"),
    508: N_("Boucle détectée"), 511: N_("Authentification réseau requise"),
}


@register
class HttpCodes(TransformTool):
    id = "http-codes"
    name = "Codes HTTP"
    category = CAT
    description = "Signification des codes de réponse HTTP (404, 503…). Laissez vide pour voir la liste complète."
    keywords = "http code statut erreur 404 500 403 réponse serveur web"
    placeholder = "Saisissez un code (ex. 418) ou un mot (ex. redirection)…"
    monospace = False

    def transform(self, text, o):
        q = text.strip().lower()
        fam = {1: "Information", 2: tr("Succès"), 3: "Redirection", 4: tr("Erreur du client"), 5: tr("Erreur du serveur")}
        rows = [(c, tr(d)) for c, d in HTTP_CODES.items() if not q or q in str(c) or q in d.lower() or q in tr(d).lower()]
        if not rows:
            return tr("Aucun code ne correspond.")
        out, last = [], None
        for c, d in rows:
            if c // 100 != last:
                last = c // 100
                out.append(f"\n— {last}xx : {fam[last]} —")
            out.append(f"{c}  {d}")
        return "\n".join(out).strip()


# --------------------------------------------------------------------------- validation

IBAN_LEN = {"FR": 27, "DE": 22, "BE": 16, "ES": 24, "IT": 27, "CH": 21, "LU": 20, "NL": 18, "GB": 22, "PT": 25,
            "MC": 27, "AT": 20, "IE": 22}


def luhn(digits: str) -> bool:
    s = 0
    for i, c in enumerate(reversed(digits)):
        d = int(c)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        s += d
    return s % 10 == 0


def _ok(ok: bool) -> str:
    return tr("✔ valide") if ok else tr("✖ invalide")


@register
class Validator(TransformTool):
    id = "validate"
    name = "Vérifier IBAN, SIRET, carte, n° de sécu"
    category = CAT
    description = "Contrôle la validité (clé de contrôle) d'un IBAN, SIREN/SIRET, numéro de carte, n° de sécurité sociale, EAN, TVA."
    keywords = "iban siret siren carte bancaire luhn sécurité sociale nir tva ean valider vérifier clé"
    placeholder = "Un numéro par ligne : le type est détecté automatiquement"
    monospace = True

    def check(self, raw: str) -> str:
        s = re.sub(r"[\s.-]", "", raw).upper()
        if re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", s):
            num = int("".join(str(int(c, 36)) for c in s[4:] + s[:4]))
            ok = num % 97 == 1 and (s[:2] not in IBAN_LEN or len(s) == IBAN_LEN[s[:2]])
            pretty = " ".join(s[i:i + 4] for i in range(0, len(s), 4))
            return f"IBAN {s[:2]} {pretty} : {_ok(ok)}"
        if re.fullmatch(r"FR[0-9A-Z]{2}\d{9}", s):
            siren = s[4:]
            key = (12 + 3 * (int(siren) % 97)) % 97
            ok = s[2:4].isdecimal() and int(s[2:4]) == key
            return tr("N° TVA intracommunautaire : {v}", v=_ok(ok) if ok else tr("✖ invalide (clé attendue {key:02d})", key=key))
        dept = s[5:7]  # affiché tel quel (2A/2B pour la Corse)
        if not s.isdecimal():
            if re.fullmatch(r"[12]\d{4}(2A|2B)\d{8}", s):
                s = s[:5] + ("19" if s[5:7] == "2A" else "18") + s[7:]  # convention de calcul de la clé
            else:
                return tr("{strip} : format non reconnu", strip=raw.strip())
        n = len(s)
        if n == 15 and s[0] in "12":
            key = 97 - int(s[:13]) % 97
            ok = key == int(s[13:])
            sexe = tr("homme") if s[0] == "1" else tr("femme")
            return (tr("N° de sécurité sociale : {v} — {sexe}, né(e) en {s}/{v2}{s2}, département {dept}", v=_ok(ok) if ok else tr("✖ invalide (clé attendue {key:02d})", key=key), sexe=sexe, s=s[3:5], v2='19' if int(s[1:3]) > dt.date.today().year % 100 else '20', s2=s[1:3], dept=dept))
        if n == 9:
            return f"SIREN : {_ok(luhn(s))}"
        if n == 14:
            ok = luhn(s) or (s.startswith("356000000") and sum(map(int, s)) % 5 == 0)
            return tr("SIRET (SIREN {s}, établissement {s2}) : {v}", s=s[:9], s2=s[9:], v=_ok(ok))
        if n in (8, 12, 13):
            tot = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(s[:-1])))
            ok = (10 - tot % 10) % 10 == int(s[-1])
            if ok or n != 13 or not luhn(s):
                return tr("{code} (code-barres) : {v}", code="UPC-A" if n == 12 else f"EAN-{n}", v=_ok(ok))
        if 13 <= n <= 19:
            brand = ("Visa" if s[0] == "4" else "Mastercard" if s[:2] in ("51", "52", "53", "54", "55") or
                     2221 <= int(s[:4]) <= 2720 else "American Express" if s[:2] in ("34", "37") else tr("carte"))
            return tr("Carte {brand} : {v}", brand=brand, v=tr("✔ numéro valide (Luhn)") if luhn(s) else tr("✖ numéro invalide"))
        return tr("{strip} : format non reconnu", strip=raw.strip())

    def transform(self, text, o):
        return "\n".join(self.check(line) for line in text.splitlines() if line.strip())


# --------------------------------------------------------------------------- chiffrement de texte


@register
class EncryptText(TransformTool):
    id = "encrypt-text"
    name = "Chiffrer un message"
    category = CAT
    description = ("Chiffre un texte avec un mot de passe (AES-256-GCM) pour l'envoyer en toute discrétion. "
                   "Le destinataire le déchiffre ici avec le même mot de passe.")
    keywords = "chiffrer message secret mot de passe aes crypter confidentiel texte"
    options = [Opt("mode", "Action", "choice", "enc", [("enc", "Chiffrer"), ("dec", "Déchiffrer")]),
               Opt("pw", "Mot de passe", "password")]
    PREFIX = "OTB1:"

    def transform(self, text, o):
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        from ..fichiers.essentiels import _derive_key

        if not text.strip():
            return ""
        if not o["pw"]:
            raise ToolError(tr("saisissez un mot de passe."))
        if o["mode"] == "enc":
            salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
            ct = AESGCM(_derive_key(o["pw"], salt, 14)).encrypt(nonce, text.encode("utf-8"), None)
            return self.PREFIX + base64.urlsafe_b64encode(salt + nonce + ct).decode()
        t = "".join(text.split())
        if t.startswith(self.PREFIX):
            t = t[len(self.PREFIX):]
        try:
            raw = base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))
            salt, nonce, ct = raw[:16], raw[16:28], raw[28:]
            return AESGCM(_derive_key(o["pw"], salt, 14)).decrypt(nonce, ct, None).decode("utf-8")
        except InvalidTag:
            raise ToolError(tr("mot de passe incorrect ou message modifié."))
        except (ValueError, IndexError):
            raise ToolError(tr("ce n'est pas un message chiffré par OpenToolbox."))


# --------------------------------------------------------------------------- cron


CRON_NAMES = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10,
              "nov": 11, "dec": 12, "sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}
CRON_MACROS = {"@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *", "@monthly": "0 0 1 * *", "@weekly": "0 0 * * 0",
               "@daily": "0 0 * * *", "@midnight": "0 0 * * *", "@hourly": "0 * * * *"}
JOURS = [N_("dimanche"), N_("lundi"), N_("mardi"), N_("mercredi"), N_("jeudi"), N_("vendredi"), N_("samedi")]
MOIS = ["", N_("janvier"), N_("février"), N_("mars"), N_("avril"), N_("mai"), N_("juin"), N_("juillet"), N_("août"),
        N_("septembre"), N_("octobre"), N_("novembre"), N_("décembre")]


def cron_field(spec: str, lo: int, hi: int) -> set[int]:
    vals: set[int] = set()
    for part in spec.lower().split(","):
        step = 1
        if "/" in part:
            part, st = part.split("/", 1)
            step = int(st)
            if step <= 0:
                raise ValueError
        if part in ("*", "?"):
            a, b = lo, hi
        elif "-" in part:
            a, b = (CRON_NAMES.get(x, None) if x in CRON_NAMES else int(x) for x in part.split("-", 1))
        else:
            a = CRON_NAMES[part] if part in CRON_NAMES else int(part)
            b = hi if step > 1 else a
        if a < lo or b > hi or a > b:
            raise ValueError
        vals.update(range(a, b + 1, step))
    return vals


@register
class CronTool(TransformTool):
    id = "cron"
    name = "Expliquer une expression cron"
    category = CAT
    description = "Traduit une planification cron (« */15 9-18 * * 1-5 ») en français et liste les prochaines exécutions."
    keywords = "cron crontab planification tâche planifiée systemd timer expression"
    placeholder = "*/15 9-18 * * 1-5"
    monospace = False

    @staticmethod
    def describe(field: str, vals: set[int], lo: int, hi: int, unit: str, names=None,
                 span: str = N_("de {a} à {b}")) -> str | None:
        if field in ("*", "?"):
            return None
        fmt = (lambda v: tr(names[v])) if names else str
        if field.startswith("*/"):
            return tr("toutes les {field} {unit}", field=field[2:], unit=tr(unit))
        s = sorted(vals)
        if len(s) > 2 and s == list(range(s[0], s[-1] + 1)):
            return tr(span, a=fmt(s[0]), b=fmt(s[-1]))
        return ", ".join(fmt(v) for v in s)

    def transform(self, text, o):
        t = text.strip()
        if not t:
            return ""
        t = CRON_MACROS.get(t.lower(), t)
        f = t.split()
        if len(f) == 6:
            f = f[1:]  # format avec secondes
        if len(f) != 5:
            raise ToolError(tr("une expression cron a 5 champs : minute heure jour mois jour-de-la-semaine."))
        try:
            mi, ho = cron_field(f[0], 0, 59), cron_field(f[1], 0, 23)
            dom, mon = cron_field(f[2], 1, 31), cron_field(f[3], 1, 12)
            dow = {d % 7 for d in cron_field(f[4], 0, 7)}
        except (ValueError, KeyError, TypeError):
            raise ToolError(tr("expression cron invalide."))
        parts = []
        if f[0] == "*" and f[1] == "*":
            parts.append(tr("Toutes les minutes"))
        elif f[0].isdecimal() and f[1].isdecimal():
            parts.append(tr("À {h:02d}:{m:02d}", h=int(f[1]), m=int(f[0])))
        else:
            m = self.describe(f[0], mi, 0, 59, N_("minutes"))
            h = self.describe(f[1], ho, 0, 23, N_("heures"))
            parts.append((tr("Minute(s) {m}", m=m) if m and not f[0].startswith("*/")
                          else (m or tr("Toutes les minutes")).capitalize())
                         + (tr(", heure(s) {h}", h=h) if h else ""))
        d = self.describe(f[2], dom, 1, 31, N_("jours"))
        if d:
            parts.append(tr("le(s) jour(s) {d} du mois", d=d))
        w = self.describe(f[4], dow, 0, 6, N_("jours"), JOURS, span="\0{a}\0{b}")
        if w:
            both = f[2][:1] not in ("*", "?") and f[4][:1] not in ("*", "?")  # sinon cron combine en « et »
            if w.startswith("\0"):  # plage de jours : « du lundi au vendredi »
                a, b = w[1:].split("\0")
                w = tr("du {a} au {b}", a=a, b=b)
            else:
                w = tr("le(s) {w}", w=w)
            parts.append((tr("ou ") if d and both else "") + w)
        mo = self.describe(f[3], mon, 1, 12, N_("mois"), MOIS)
        if mo:
            parts.append(tr("en {mo}", mo=mo))
        desc = ", ".join(parts) + "."
        # prochaines exécutions
        now = dt.datetime.now().replace(second=0, microsecond=0) + dt.timedelta(minutes=1)
        runs, day = [], now.date()
        # comme Vixie cron : un champ qui commence par « * » (y compris */n) ne compte pas comme restreint
        restricted_dom, restricted_dow = f[2][:1] not in ("*", "?"), f[4][:1] not in ("*", "?")
        for _ in range(366 * 5):
            if day.month in mon:
                in_dom, in_dow = day.day in dom, (day.isoweekday() % 7) in dow
                ok = (in_dom or in_dow) if restricted_dom and restricted_dow else in_dom and in_dow
                if ok:
                    for h in sorted(ho):
                        for m in sorted(mi):
                            moment = dt.datetime(day.year, day.month, day.day, h, m)
                            if moment >= now:
                                runs.append(moment)
                                if len(runs) >= 8:
                                    break
                        if len(runs) >= 8:
                            break
            if len(runs) >= 8:
                break
            day += dt.timedelta(days=1)
        nxt = "\n".join(tr("  • {wd} {d} {month} {y} à {t:%H:%M}", wd=tr(JOURS[r.isoweekday() % 7]), d=r.day,
                            month=tr(MOIS[r.month]), y=r.year, t=r) for r in runs)
        return tr("{desc}\n\nProchaines exécutions :\n{v}", desc=desc, v=nxt or '  (aucune dans les 5 prochaines années)')


# --------------------------------------------------------------------------- générateurs

PRENOMS = ("Emma Louise Jade Alice Chloé Lina Léa Rose Anna Mila Inès Julia Ambre Léna Zoé Manon Camille Sarah Juliette "
           "Lucie Gabriel Léo Raphaël Louis Arthur Jules Maël Lucas Hugo Noah Adam Paul Sacha Tom Nathan Théo Victor "
           "Martin Éthan Mathis Nina Clara Margaux Antoine Thomas Maxime Pierre Clément Romain Julien").split()
NOMS = ("Martin Bernard Thomas Petit Robert Richard Durand Dubois Moreau Laurent Simon Michel Lefebvre Leroy Roux "
        "David Bertrand Morel Fournier Girard Bonnet Dupont Lambert Fontaine Rousseau Vincent Muller Lefèvre Faure "
        "André Mercier Blanc Guérin Boyer Garnier Chevalier François Legrand Gauthier Garcia Perrin Robin Clément "
        "Morin Nicolas Henry Roussel Mathieu Gautier Masson").split()
VILLES = [("Paris", "75001"), ("Marseille", "13001"), ("Lyon", "69001"), ("Toulouse", "31000"), ("Nice", "06000"),
          ("Nantes", "44000"), ("Montpellier", "34000"), ("Strasbourg", "67000"), ("Bordeaux", "33000"),
          ("Lille", "59000"), ("Rennes", "35000"), ("Reims", "51100"), ("Toulon", "83000"), ("Grenoble", "38000"),
          ("Dijon", "21000"), ("Angers", "49000"), ("Nîmes", "30000"), ("Clermont-Ferrand", "63000"),
          ("Le Mans", "72000"), ("Brest", "29200"), ("Tours", "37000"), ("Amiens", "80000"), ("Limoges", "87000"),
          ("Annecy", "74000"), ("Metz", "57000"), ("Besançon", "25000"), ("Perpignan", "66000"), ("Caen", "14000")]
RUES = ("de la République|Victor Hugo|Jean Jaurès|de la Paix|Pasteur|du Général de Gaulle|des Écoles|de l'Église|"
        "du Moulin|des Lilas|de la Gare|Gambetta|Voltaire|des Tilleuls|du Château|Émile Zola|de Verdun").split("|")
VOIES = ["rue", "avenue", "boulevard", "place", "allée", "impasse", "chemin"]
METIERS = ("Développeuse|Comptable|Infirmier|Professeure|Architecte|Boulanger|Graphiste|Ingénieure|Médecin|"
           "Avocat|Chef de projet|Électricien|Journaliste|Pharmacienne|Commercial|Designer UX").split("|")
DOMAINES = ["exemple.fr", "exemple.com", "test.fr", "mail.example", "demo.org"]


def _strip(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace(" ", "")


@register
class FakeData(GeneratorTool):
    id = "fake-data"
    name = "Données de test fictives"
    category = CAT
    description = "Génère des personnes fictives (nom, e-mail, téléphone, adresse, date de naissance…) en CSV, JSON ou SQL."
    keywords = "fausses données test fictif mock faker jeu de données csv json sql personnes"
    options = [
        Opt("count", "Nombre de lignes", "int", 20, minimum=1, maximum=10000),
        Opt("fmt", "Format", "choice", "csv", [("csv", "CSV"), ("json", "JSON"), ("sql", "SQL (INSERT)"), ("md", "Tableau Markdown")]),
        Opt("fields", "Champs", "str", "prenom, nom, email, telephone, ville",
            help="Au choix : id, prenom, nom, email, telephone, adresse, cp, ville, naissance, age, metier, uuid, "
                 "societe, iban, montant, actif"),
    ]

    def row(self, i, fields, rnd):
        p, n = rnd.choice(PRENOMS), rnd.choice(NOMS)
        ville, cp = rnd.choice(VILLES)
        birth = dt.date(1950, 1, 1) + dt.timedelta(days=rnd.randrange(0, 365 * 55))
        today = dt.date.today()
        val = {
            "id": i + 1, "prenom": p, "nom": n,
            "email": f"{_strip(p)}.{_strip(n)}{rnd.choice(['', str(rnd.randint(1, 99))])}@{rnd.choice(DOMAINES)}",
            "telephone": "0" + rnd.choice("67") + " " + " ".join(f"{rnd.randint(0, 99):02d}" for _ in range(4)),
            "adresse": f"{rnd.randint(1, 180)} {rnd.choice(VOIES)} {rnd.choice(RUES)}", "cp": cp, "ville": ville,
            "naissance": birth.isoformat(),
            "age": today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day)),
            "metier": rnd.choice(METIERS), "uuid": str(__import__("uuid").UUID(int=rnd.getrandbits(128), version=4)),
            "societe": f"{rnd.choice(NOMS)} {rnd.choice(['SARL', 'SAS', '& Fils', 'Conseil', 'Industries'])}",
            "iban": "FR76 " + " ".join(f"{rnd.randint(0, 9999):04d}" for _ in range(5)) + f" {rnd.randint(0, 999):03d}",
            "montant": round(rnd.uniform(5, 5000), 2), "actif": rnd.random() < 0.8,
        }
        return {f: val[f] for f in fields}

    def generate(self, o):
        import csv
        import io
        import random

        fields = [f.strip().lower() for f in o["fields"].replace(";", ",").split(",") if f.strip()]
        known = {"id", "prenom", "nom", "email", "telephone", "adresse", "cp", "ville", "naissance", "age", "metier",
                 "uuid", "societe", "iban", "montant", "actif"}
        bad = [f for f in fields if f not in known]
        if bad or not fields:
            raise ToolError(tr("champ(s) inconnu(s) : {v}. Disponibles : {join}", v=', '.join(bad) or '(aucun)', join=', '.join(sorted(known))))
        rnd = random.Random()  # noqa: S311 (données de test fictives)
        rows = [self.row(i, fields, rnd) for i in range(o["count"])]
        if o["fmt"] == "json":
            return json.dumps(rows, indent=2, ensure_ascii=False)
        if o["fmt"] == "sql":
            def q(v):
                return str(v).upper() if isinstance(v, bool) else str(v) if isinstance(v, (int, float)) else \
                    "'" + str(v).replace("'", "''") + "'"
            return "\n".join(f"INSERT INTO personnes ({', '.join(fields)}) VALUES ({', '.join(q(r[f]) for f in fields)});"  # noqa: S608 (SQL généré pour l'utilisateur, jamais exécuté)
                             for r in rows)
        if o["fmt"] == "md":
            from .essentiels import _markdown

            return _markdown([fields] + [[str(r[f]) for f in fields] for r in rows])
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        return buf.getvalue()


@register
class RandomPicker(GeneratorTool):
    id = "random"
    name = "Tirage au sort et hasard"
    category = CAT
    description = "Tire au sort des gagnants, mélange une liste, fait des équipes, lance des dés, pile ou face, nombre aléatoire."
    keywords = "tirage au sort hasard aléatoire dé pile face équipes mélanger gagnant concours loterie"
    options = [
        Opt("mode", "Action", "choice", "pick", [("pick", "Tirer au sort dans une liste"), ("shuffle", "Mélanger une liste"),
                                                 ("teams", "Former des équipes"), ("number", "Nombre aléatoire"),
                                                 ("dice", "Lancer des dés"), ("coin", "Pile ou face")]),
        Opt("items", "Liste (séparée par des virgules ou des retours à la ligne)", "str", "Alice, Bob, Chloé, David, Emma, Farid",
            visible_if=("mode", ("pick", "shuffle", "teams"))),
        Opt("n", "Nombre de gagnants / d'équipes", "int", 1, minimum=1, maximum=1000, visible_if=("mode", ("pick", "teams"))),
        Opt("lo", "Minimum", "int", 1, minimum=-1_000_000, maximum=1_000_000, visible_if=("mode", ("number",))),
        Opt("hi", "Maximum", "int", 100, minimum=-1_000_000, maximum=1_000_000, visible_if=("mode", ("number",))),
        Opt("count", "Combien", "int", 1, minimum=1, maximum=1000, visible_if=("mode", ("number", "dice", "coin"))),
        Opt("faces", "Faces du dé", "choice", 6, [(4, "4"), (6, "6"), (8, "8"), (10, "10"), (12, "12"), (20, "20"),
                                                  (100, "100")], visible_if=("mode", ("dice",))),
    ]

    def generate(self, o):
        r = secrets.SystemRandom()
        items = [x.strip() for x in re.split(r"[,\n;]", o["items"]) if x.strip()]
        m = o["mode"]
        if m in ("pick", "shuffle", "teams") and not items:
            raise ToolError(tr("saisissez une liste."))
        if m == "pick":
            if o["n"] > len(items):
                raise ToolError(tr("plus de gagnants que de participants."))
            win = r.sample(items, o["n"])
            return tr("🎉 Tiré(s) au sort :\n\n") + "\n".join(f"{k}. {w}" for k, w in enumerate(win, 1))
        if m == "shuffle":
            r.shuffle(items)
            return "\n".join(f"{k}. {w}" for k, w in enumerate(items, 1))
        if m == "teams":
            r.shuffle(items)
            n = min(o["n"], len(items)) if o["n"] > 1 else 2
            teams = [items[k::n] for k in range(n)]
            return "\n\n".join(f"Équipe {k + 1} ({len(t)}) : " + ", ".join(t) for k, t in enumerate(teams))
        if m == "number":
            lo, hi = sorted((o["lo"], o["hi"]))
            return ", ".join(str(r.randint(lo, hi)) for _ in range(o["count"]))
        if m == "dice":
            rolls = [r.randint(1, o["faces"]) for _ in range(o["count"])]
            faces = "⚀⚁⚂⚃⚄⚅"
            show = " ".join(faces[x - 1] for x in rolls) if o["faces"] == 6 else ", ".join(map(str, rolls))
            return f"🎲 {show}\n\nTotal : {sum(rolls)}" if len(rolls) > 1 else f"🎲 {show}"
        res = [r.choice(["Pile", "Face"]) for _ in range(o["count"])]
        return "\n".join(res) + (f"\n\nPile : {res.count('Pile')} • Face : {res.count('Face')}" if len(res) > 1 else "")


# --------------------------------------------------------------------------- codes-barres


BARCODES = [("ean13", N_("EAN-13 (produits)")), ("ean8", "EAN-8"), ("upca", N_("UPC-A (Amérique du Nord)")),
            ("isbn13", N_("ISBN-13 (livres)")), ("code128", N_("Code 128 (texte libre, logistique)")), ("code39", N_("Code 39")),
            ("itf", N_("ITF (cartons)")), ("codabar", N_("Codabar (bibliothèques)")), ("gs1_128", "GS1-128")]


@register
class BarcodeTool(Tool):
    id = "barcode"
    name = "Générateur de codes-barres"
    category = CAT
    description = "Crée des codes-barres EAN-13, UPC, ISBN, Code 128, Code 39… en PNG ou SVG ; la clé de contrôle est calculée."
    keywords = "code-barres barcode ean13 ean upc isbn code128 étiquette produit"

    def create_widget(self):
        return BarcodePage(self)


class BarcodePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Code-barres"))
        row = QHBoxLayout()
        self.kind = QComboBox()
        for k, lab in BARCODES:
            self.kind.addItem(tr(lab), k)
        self.data = QLineEdit("3017620422003")
        self.data.setPlaceholderText(tr("Chiffres ou texte à encoder"))
        self.text = QComboBox()
        self.text.addItem(tr("Texte sous le code"), True)
        self.text.addItem(tr("Sans texte"), False)
        row.addWidget(self.kind)
        row.addWidget(self.data, 1)
        row.addWidget(self.text)
        bl.addLayout(row)
        lay.addWidget(box)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(220)
        self.preview.setStyleSheet("background: white; border-radius: 10px;")
        lay.addWidget(self.preview, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        btns = QHBoxLayout()
        for lab, fn in ((tr("Copier l'image"), self.copy), (tr("Enregistrer en PNG…"), lambda: self.save("png")),
                        (tr("Enregistrer en SVG…"), lambda: self.save("svg"))):
            b = QPushButton(lab)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        lay.addLayout(btns)
        self.png = b""
        self.kind.currentIndexChanged.connect(self.update)
        self.data.textChanged.connect(self.update)
        self.text.currentIndexChanged.connect(self.update)
        self.update()

    def build(self, fmt: str) -> bytes:
        import io

        import barcode
        from barcode.writer import ImageWriter, SVGWriter

        data = self.data.text().strip()
        if not data:
            raise ToolError(tr("saisissez le contenu du code-barres."))
        cls = barcode.get_barcode_class(self.kind.currentData())
        writer = ImageWriter() if fmt == "png" else SVGWriter()
        buf = io.BytesIO()
        opts = {"write_text": self.text.currentData(), "module_height": 18.0, "font_size": 12, "quiet_zone": 4}
        if fmt == "png":
            opts["dpi"] = 300
        try:
            code = cls(data, writer=writer)
            code.write(buf, options=opts)  # certains formats (Codabar…) ne vérifient le contenu qu'au dessin
        except Exception as e:  # noqa: BLE001 (python-barcode lève des erreurs variées)
            msg = str(e)
            m = re.search(r"must have (\d+) digits", msg)
            if m:
                msg = tr("ce type demande {group} chiffres (sans la clé de contrôle)", group=m.group(1))
            elif "only contain numbers" in msg or "numeric" in msg.lower():
                msg = tr("ce type n'accepte que des chiffres")
            raise ToolError(tr("contenu invalide : {msg}", msg=msg) if msg else tr("contenu invalide pour ce type de code-barres."))
        self.full = code.get_fullcode()
        return buf.getvalue()

    def update(self):
        try:
            self.png = self.build("png")
        except ToolError as e:
            self.png = b""
            self.preview.clear()
            self.status.setText(f"⚠ {e}")
            self.status.setStyleSheet("color: #d33;")
            return
        img = QImage.fromData(self.png)
        pm = QPixmap.fromImage(img)
        self.preview.setPixmap(pm.scaled(min(700, pm.width()), 200, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation))
        extra = tr(" — code complet avec clé : {full}", full=self.full) if self.full != self.data.text().strip() else ""
        self.status.setText(tr("✔ Code valide{extra}", extra=extra))
        self.status.setStyleSheet("")

    def copy(self):
        if self.png:
            QGuiApplication.clipboard().setImage(QImage.fromData(self.png))
            self.status.setText(tr("Image copiée dans le presse-papiers."))

    def save(self, fmt):
        from ...core import output_root

        try:
            data = self.png if fmt == "png" else self.build("svg")
        except ToolError as e:
            error(self, str(e))
            return
        if not data:
            return
        default = str(output_root() / f"code-barres {self.data.text().strip()[:40]}.{fmt}")
        p, _ = QFileDialog.getSaveFileName(self, tr("Enregistrer"), default, f"{fmt.upper()} (*.{fmt})")
        if p:
            with open(p, "wb") as f:
                f.write(data)
            self.status.setText(tr("Enregistré : {p}", p=p))
