"""Outils web : noms de domaine internationaux (Punycode), mots de passe Apache (.htpasswd, Basic Auth), carte vCard."""
from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import urlsplit

from ...core import Opt, ToolError
from .. import register
from .essentiels import GeneratorTool, TransformTool
from ...i18n import tr

CAT = "Texte et développement"


# --------------------------------------------------------------------------- Punycode


def idna_convert(line: str, mode: str) -> str:
    """Un domaine (ou l'hôte d'une adresse web) en Punycode (« café.fr » → « xn--caf-dma.fr ») ou l'inverse."""
    s = line.strip()
    if not s:
        return ""
    host = urlsplit(s).hostname if "://" in s else s
    if not host:
        raise ToolError(tr("adresse sans nom de domaine : {s}", s=s))
    if mode == "auto":
        mode = "dec" if "xn--" in host.lower() else "enc"
    try:
        new = host.encode("idna").decode("ascii") if mode == "enc" else host.encode("ascii").decode("idna")
    except UnicodeError as e:
        raise ToolError(tr("nom de domaine invalide : {s}", s=host)) from e
    return s.replace(host, new, 1) if host in s else new  # urlsplit met l'hôte en minuscules


@register
class Punycode(TransformTool):
    id = "punycode"
    name = "Punycode (domaines accentués)"
    category = CAT
    description = ("Convertit un nom de domaine accentué ou non latin en Punycode (café.fr → xn--caf-dma.fr) et "
                   "inversement, une valeur par ligne. Les adresses web complètes sont acceptées.")
    keywords = "punycode idn idna domaine accent xn-- dns url internationalisé"
    options = [Opt("mode", "Sens", "choice", "auto", [("auto", "Automatique"), ("enc", "Domaine → Punycode"),
                                                      ("dec", "Punycode → domaine")])]

    def transform(self, text, o):
        return "\n".join(idna_convert(line, o["mode"]) for line in text.splitlines())


# --------------------------------------------------------------------------- .htpasswd et Basic Auth

_ITOA64 = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def apr1(password: str, salt: str | None = None) -> str:
    """Empreinte « $apr1$ » d'Apache (MD5 répété 1000 fois), comprise par Apache et nginx."""
    salt = (salt or "".join(secrets.choice(_ITOA64) for _ in range(8)))[:8]
    pw, sb = password.encode(), salt.encode()
    md5 = hashlib.md5
    ctx = pw + b"$apr1$" + sb
    alt = md5(pw + sb + pw).digest()
    for i in range(len(pw), 0, -16):
        ctx += alt[:min(16, i)]
    i = len(pw)
    while i:
        ctx += b"\0" if i & 1 else pw[:1]
        i >>= 1
    final = md5(ctx).digest()
    for i in range(1000):
        c = (pw if i & 1 else final) + (sb if i % 3 else b"") + (pw if i % 7 else b"") + (final if i & 1 else pw)
        final = md5(c).digest()

    def to64(v: int, n: int) -> str:
        out = ""
        for _ in range(n):
            out += _ITOA64[v & 0x3F]
            v >>= 6
        return out

    enc = "".join(to64(final[a] << 16 | final[b] << 8 | final[c], 4)
                  for a, b, c in ((0, 6, 12), (1, 7, 13), (2, 8, 14), (3, 9, 15), (4, 10, 5)))
    return f"$apr1${salt}${enc}{to64(final[11], 2)}"


def htpasswd_sha1(password: str) -> str:
    return "{SHA}" + base64.b64encode(hashlib.sha1(password.encode()).digest()).decode()  # noqa: S324 (format {SHA} imposé par Apache)


@register
class Htpasswd(GeneratorTool):
    id = "htpasswd"
    name = "Fichier .htpasswd et en-tête Basic Auth"
    category = CAT
    description = ("Crée la ligne à ajouter dans un fichier .htpasswd (Apache, nginx) et l'en-tête HTTP "
                   "« Authorization: Basic » d'un identifiant et d'un mot de passe.")
    keywords = "htpasswd apache nginx basic auth authentification http authorization en-tête apr1 mot de passe"
    sensitive = True
    options = [
        Opt("user", "Identifiant", "str", "admin"),
        Opt("password", "Mot de passe", "password", ""),
        Opt("algo", "Format", "choice", "apr1", [("apr1", "APR1-MD5 (Apache, nginx)"),
                                                  ("sha1", "SHA-1 (ancien, déconseillé)")]),
    ]

    def generate(self, o):
        user = o["user"].strip()
        if not user or ":" in user:
            raise ToolError(tr("l'identifiant doit être rempli et ne pas contenir « : »."))
        if not o["password"]:
            raise ToolError(tr("saisissez un mot de passe."))
        line = f"{user}:{apr1(o['password']) if o['algo'] == 'apr1' else htpasswd_sha1(o['password'])}"
        basic = base64.b64encode(f"{user}:{o['password']}".encode()).decode()
        return "\n".join([
            tr("Ligne pour le fichier .htpasswd :"), line, "",
            tr("En-tête HTTP :"), f"Authorization: Basic {basic}", "",
            tr("Avec curl :"), f"curl -u '{user}:…' https://…",
            "",
            tr("Le Basic Auth n'est qu'un encodage, pas un chiffrement : ne l'utilisez qu'en HTTPS."),
        ])


# --------------------------------------------------------------------------- vCard


def vcard_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def make_vcard(o: dict) -> str:
    v = {k: vcard_escape(str(val).strip()) for k, val in o.items()}
    full = " ".join(x for x in (v["first"], v["last"]) if x) or v["org"]
    if not full:
        raise ToolError(tr("indiquez au moins un nom, un prénom ou une organisation."))
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"N:{v['last']};{v['first']};;;", f"FN:{full}"]
    for key, fmt in (("org", "ORG:{}"), ("title", "TITLE:{}"), ("mobile", "TEL;TYPE=CELL:{}"),
                     ("phone", "TEL;TYPE=WORK,VOICE:{}"), ("email", "EMAIL;TYPE=INTERNET:{}"), ("url", "URL:{}")):
        if v[key]:
            lines.append(fmt.format(v[key]))
    if any(v[k] for k in ("street", "zip", "city", "country")):
        lines.append(f"ADR;TYPE=WORK:;;{v['street']};{v['city']};;{v['zip']};{v['country']}")
    if v["note"]:
        lines.append(f"NOTE:{v['note']}")
    lines.append("END:VCARD")
    return "\r\n".join(lines)  # la norme impose CRLF


@register
class VCard(GeneratorTool):
    id = "vcard"
    name = "Carte de visite (vCard)"
    category = CAT
    description = ("Crée une fiche contact vCard (.vcf) à importer dans un carnet d'adresses ou à mettre dans un "
                   "QR code (outil « Générateur de QR code »).")
    keywords = "vcard vcf contact carte de visite carnet adresses qr code téléphone"
    options = [
        Opt("first", "Prénom", "str", ""),
        Opt("last", "Nom", "str", ""),
        Opt("org", "Organisation", "str", ""),
        Opt("title", "Fonction", "str", ""),
        Opt("mobile", "Téléphone portable", "str", ""),
        Opt("phone", "Téléphone fixe", "str", ""),
        Opt("email", "E-mail", "str", ""),
        Opt("url", "Site web", "str", ""),
        Opt("street", "Adresse", "str", ""),
        Opt("zip", "Code postal", "str", ""),
        Opt("city", "Ville", "str", ""),
        Opt("country", "Pays", "str", ""),
        Opt("note", "Note", "str", ""),
    ]

    def generate(self, o):
        return make_vcard(o).replace("\r\n", "\n")  # affichage ; le copier-coller reste valide pour les carnets
