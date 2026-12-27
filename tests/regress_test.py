"""Non-régression : comportements corrigés après la revue « zéro bug » (décembre 2026).

    python tests/regress_test.py

Chaque cas reproduit un bug réel corrigé ; le test échoue (code 1) s'il réapparaît.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import random
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

if hasattr(time, "tzset"):  # Linux, macOS : heure de Paris pour les cas de changement d'heure
    os.environ["TZ"] = "Europe/Paris"
    time.tzset()

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.core import headless_qt_env  # noqa: E402

headless_qt_env()
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SETTINGS = tempfile.mkdtemp(prefix="otb-regress-settings-")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, SETTINGS)
app = QApplication([])
app.setOrganizationName("OpenToolbox-tests")
app.setApplicationName("OpenToolbox-tests")

from opentoolbox import mcp_server as m  # noqa: E402
from opentoolbox.app import matches  # noqa: E402
from opentoolbox.core import ToolError, from_timestamp, utc_from_timestamp  # noqa: E402
from opentoolbox.theme import prefs  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402
from opentoolbox.tools.documents.conversion import check_office_input  # noqa: E402
from opentoolbox.tools.utilitaires.essentiels import business_days, french_holidays  # noqa: E402

failures: list[str] = []
T = {t.id: t for t in load_all()}


def check(label: str, ok: bool, detail: str = "") -> None:
    if not ok:
        failures.append(f"{label}{' : ' + detail if detail else ''}")


def refused(fn) -> bool:
    try:
        fn()
    except ToolError:
        return True
    return False


# recherche insensible aux accents
check("recherche « video »", sum(matches(t, "video") for t in T.values()) == sum(matches(t, "vidéo") for t in T.values()) > 10)
check("recherche « decouper »", any(matches(t, "decouper") for t in T.values()))

# dates : avant 1970 (Windows), hors limites, changement d'heure
check("from_timestamp avant 1970", from_timestamp(-86400 * 400).year == 1968)
check("from_timestamp aberrant", from_timestamp(1e20) == dt.datetime(1970, 1, 1))
check("utc_from_timestamp an 1", utc_from_timestamp(-62135596800).year == 1)
for s in ("-1", "-5000000", "31/12/1899", "1700000000"):
    try:
        T["timestamp"].transform(s, {})
    except Exception as e:  # noqa: BLE001
        failures.append(f"horodatage {s} : {type(e).__name__}: {e}")
check("horodatage hors limites refusé", refused(lambda: T["timestamp"].transform("99999999999999999999999", {})))
check("jours en français", "mardi 14 juillet 2026" in T["timestamp"].transform("2026-07-14 12:00", {}))
if dt.datetime(2026, 1, 15, 12).astimezone().utcoffset() == dt.timedelta(hours=1) and \
        dt.datetime(2026, 7, 15, 12).astimezone().utcoffset() == dt.timedelta(hours=2):  # heure de Paris
    out = T["timestamp"].transform("1774747800", {})  # 29/03/2026 01:30 UTC, juste après le passage à l'heure d'été
    check("changement d'heure (mars)", "2026-03-29T03:30:00+02:00" in out, out.splitlines()[4] if out else "")
    out = T["timestamp"].transform("2026-10-25T01:30:00Z", {})
    check("changement d'heure (octobre)", "2026-10-25T02:30:00+01:00" in out)


def b64(o) -> str:
    return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")


for payload in ({"exp": 1e20, "iat": -5000000}, [1, 2], "texte"):
    try:
        T["jwt"].transform(f"{b64({'alg': 'HS256'})}.{b64(payload)}.sig", {})
    except Exception as e:  # noqa: BLE001
        failures.append(f"JWT contenu {payload!r} : {type(e).__name__}: {e}")
check("JWT durée en français", "jour" in T["jwt"].transform(f"{b64({'alg': 'x'})}.{b64({'exp': 4000000000})}.s", {}))
check("JWT mal formé refusé", refused(lambda: T["jwt"].transform("....", {})))

# exposants et chiffres non ASCII
for tid in ("roman", "spell", "lines", "validate", "cron"):
    try:
        T[tid].transform("²", {o.key: m.opt_default(o) for o in T[tid].options})
    except ToolError:
        pass
    except Exception as e:  # noqa: BLE001
        failures.append(f"{tid} « ² » : {type(e).__name__}: {e}")

# filet commun des outils de texte
for tid in ("json", "yaml-json", "base64", "hash-text"):
    o = {x.key: m.opt_default(x) for x in T[tid].options}
    for s in ("[" * 5000, "a\ud800b"):
        try:
            T[tid].transform(s, o)
        except ToolError:
            pass
        except Exception as e:  # noqa: BLE001
            failures.append(f"{tid} {s[:6]!r} : {type(e).__name__}: {e}")

# jours ouvrés : calcul direct identique au calcul jour par jour, et instantané
def slow(a, b, h):
    if b < a:
        return -slow(b, a, h)
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        n += d.weekday() < 5 and not (h and d in french_holidays(d.year))
    return n


rnd = random.Random(7)
for _ in range(500):
    a = dt.date(1900, 1, 1) + dt.timedelta(days=rnd.randrange(60000))
    b = a + dt.timedelta(days=rnd.randrange(-2000, 2000))
    h = rnd.random() < 0.5
    if slow(a, b, h) != business_days(a, b, h):
        failures.append(f"jours ouvrés {a} → {b} ({h})")
        break
t0 = time.perf_counter()
business_days(dt.date(1752, 9, 14), dt.date(9999, 12, 31), True)
check("jours ouvrés sur 8 000 ans en moins de 1 s", time.perf_counter() - t0 < 1)

# conversion bureautique : fichiers abîmés refusés, documents protégés et exports texte acceptés
d = Path(tempfile.mkdtemp(prefix="otb-regress-"))
for name, data, ok in (("protege.docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600, True),
                       ("export.xlsx", b"<html><table><tr><td>1</td></tr></table></html>", True),
                       ("vrai.docx", b"PK\x03\x04" + bytes(100), True),
                       ("abime.docx", random.Random(1).randbytes(800), False),
                       ("faux.pdf", b"\x00\x01\x02" * 100, False), ("vide.docx", b"", False)):
    (d / name).write_bytes(data)
    check(f"contrôle Office {name}", refused(lambda name=name: check_office_input(d / name)) != ok)

# serveur MCP : réglages abîmés → tout fermé ; dossiers inutilisables → tout refusé
for dis, roots in (('"Système"', "[]"), ("5", "[]"), ("[]", '"C:/Users/moi"'), ("[]", "[1]")):
    prefs().set("mcp/disabled_categories", dis)
    prefs().set("mcp/allowed_roots", roots)
    st = m.mcp_settings()
    check(f"MCP réglages abîmés {dis} {roots}", st["damaged"] and len(st["disabled"]) >= 8)
prefs().set("mcp/disabled_categories", "[]")
prefs().set("mcp/allowed_roots", "[]")
m.set_allowed_roots([], require_roots=True)
check("MCP aucun dossier standard disponible", refused(lambda: m.local_path(str(Path(__file__).resolve()), "f")))
for bad_root in ("dossier/relatif", "~otb-inconnu/docs", str(Path.home() / "a\x00b")):
    m.set_allowed_roots([bad_root])
    check("MCP dossiers inutilisables", refused(lambda: m.local_path(str(Path(__file__).resolve()), "f")))
m.set_allowed_roots([])
check("MCP sans limite", not refused(lambda: m.local_path(str(Path(__file__).resolve()), "f")))
# sans dossier choisi : dossiers usuels, jamais tout le disque ; aucune limite seulement sur demande explicite
check("MCP limite par défaut", bool(m.effective_roots({"roots": [], "unrestricted": False})))
check("MCP aucune limite demandée", m.effective_roots({"roots": ["C:/x"], "unrestricted": True}) == [])
check("MCP dossiers choisis", m.effective_roots({"roots": ["C:/x"], "unrestricted": False}) == ["C:/x"])
check("MCP ~/.ssh hors des dossiers par défaut",
      not any(Path(r).resolve() == Path.home().resolve() for r in m.default_roots()))
m.set_allowed_roots([str(Path.home())])
check("MCP octet nul (avec dossiers autorisés)", refused(lambda: m.local_path(str(Path.home() / "a\x00b"), "f")))
m.set_allowed_roots([])
check("MCP octet nul", refused(lambda: m.local_path(str(Path.home() / "a\x00b"), "f")))

# lien symbolique dans un dossier autorisé vers l'extérieur : refusé aussi quand l'IA donne le dossier entier
import tempfile  # noqa: E402

with tempfile.TemporaryDirectory() as _tmp:
    _allowed, _secret = Path(_tmp) / "autorise", Path(_tmp) / "secret.txt"
    _allowed.mkdir()
    _secret.write_text("secret", encoding="utf-8")
    try:
        (_allowed / "lien.txt").symlink_to(_secret)
    except OSError:  # Windows sans le mode développeur : pas de lien symbolique possible
        print("· lien symbolique impossible ici : cas ignoré")
    else:
        m.set_allowed_roots([str(_allowed)])
        _zip = m.exposed_tools()["zip"].tool
        _txt = next(e.tool for e in m.exposed_tools().values() if e.kind == "batch" and "txt" in e.tool.extensions)
        check("MCP lien vers l'extérieur (fichier)", refused(lambda: m.collect_files(_txt, str(_allowed / "lien.txt"))))
        check("MCP lien vers l'extérieur (dossier)", refused(lambda: m.collect_files(_txt, str(_allowed))))
        check("MCP lien vers l'extérieur (dossier, ZIP)", refused(lambda: m.collect_files(_zip, str(_allowed))))
        (_allowed / "lien.txt").unlink()
        (_allowed / "a.txt").write_text("a", encoding="utf-8")
        check("MCP dossier sans lien", not refused(lambda: m.collect_files(_txt, str(_allowed))))
    m.set_allowed_roots([])

# chemins saisis : nom trop long (Linux, macOS), octet nul → « introuvable », jamais d'exception
from opentoolbox.core import existing_dir, existing_file  # noqa: E402

for s in ("x" * 5000, "/" + "x" * 300, "a\x00b", "", "   "):
    try:
        check(f"chemin saisi {s[:8]!r}", existing_dir(s) is None and existing_file(s) is None)
    except Exception as e:  # noqa: BLE001
        failures.append(f"chemin saisi {s[:8]!r} : {type(e).__name__}: {e}")
check("chemin saisi valide", existing_dir(str(Path.home())) is not None)
check("MCP entier infini", refused(lambda: m.coerce(T["password"].options[0], 1e309)))


# signets illisibles : erreur claire, pas « ce PDF n'a pas de signets » ni une liste vide enregistrée telle quelle
class _BadOutline:
    @property
    def outline(self):
        raise ValueError("table des signets abîmée")


from opentoolbox.tools.pdf.contenu import read_outline  # noqa: E402

check("signets illisibles signalés", refused(lambda: read_outline(_BadOutline())))

# nombres à la française tant que l'interface est en français (num() ne les touche qu'en anglais)
from opentoolbox.tools.utilitaires.essentiels import fmt_num  # noqa: E402

check("nombres à la française", fmt_num(1234567.5) == "1 234 567,5" and fmt_num(1 / 3) == "0,33333333", fmt_num(1234567.5))

# statistiques : un nombre infini (« 1e309 ») ou une somme qui déborde est refusé, pas une exception
check("stats nombre infini", refused(lambda: T["stats"].transform("1e309", {})))
check("stats dépassement", refused(lambda: T["stats"].transform("1e308 1e308", {})))

# --- revue de code (décembre 2026) ---------------------------------------------------------------------------
import subprocess  # noqa: E402
import tarfile  # noqa: E402
import zipfile  # noqa: E402

from opentoolbox.core import Job, parse_time, run_batch, unique_path  # noqa: E402

JOB = Job(lambda j: None)
WORK = Path(tempfile.mkdtemp(prefix="otb-regress-review-"))
EVIL = "(a|aa)+$"  # retour arrière exponentiel : des heures avec re sur 40 lettres
EVIL_TEXT = "a" * 40 + "b"

# expressions de l'utilisateur : refusées en temps borné, jamais de blocage
t0 = time.monotonic()
FR = {"repl": "x", "regex": True, "case": False, "word": False}
check("regex coûteuse refusée (rechercher-remplacer)", refused(lambda: T["find-replace"].transform(EVIL_TEXT, {**FR, "find": EVIL})))
check("regex coûteuse : arrêt rapide", time.monotonic() - t0 < 10, f"{time.monotonic() - t0:.1f} s")
check("regex : groupes", T["find-replace"].transform("ab cd", {**FR, "find": r"(\w+) (\w+)", "repl": r"\2 \1"}) == "cd ab")
check("regex : texte littéral", T["find-replace"].transform("1+1", {**FR, "regex": False, "find": "+", "repl": "\\"}) == "1\\1")
src = WORK / "lettres.txt"
src.write_text(EVIL_TEXT, encoding="utf-8")
RF = {"find": EVIL, "repl": "x", "regex": True, "case": True, "dry": True}
check("regex coûteuse refusée (remplacer dans des fichiers)",
      refused(lambda: T["replace-in-files"].process(JOB, src, RF, WORK)))
check("remplacement : groupe absent refusé",
      refused(lambda: T["replace-in-files"].process(JOB, src, {**RF, "find": "(a)", "repl": r"\3"}, WORK)))

from opentoolbox.tools.pdf.contenu import find_all, redaction_patterns  # noqa: E402

check("regex coûteuse refusée (caviardage)", refused(lambda: find_all(redaction_patterns({"regex": EVIL})[0][1], EVIL_TEXT)))
check("caviardage : préréglage IBAN", len(find_all(redaction_patterns({"iban": True})[0][1], "FR76 3000 6000 0112 3456 7890 189")) == 1)

# archives : extraction normale, chemins dangereux et bombe de décompression refusés
import lzma  # noqa: E402

from opentoolbox.tools.fichiers import essentiels as fe  # noqa: E402

# Les originaux et les fichiers étrangers au lot survivent à un conflit en deuxième passe.
with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    a, b, busy = (directory / n for n in ("a.txt", "b.txt", "occupe.txt"))
    old_tmp = directory / f".otb-rename-{os.getpid()}-0.txt"
    old_undo = directory / f".otb-undo-{os.getpid()}-a.txt"
    originals = {p: p.name.encode() for p in (a, b, busy, old_tmp, old_undo)}
    for p, data in originals.items():
        p.write_bytes(data)
    try:
        fe.rename_pairs([(a, b), (b, busy)])
    except FileExistsError:
        pass
    else:
        failures.append("renommage : destination occupée acceptée")
    check("renommage annulé sans perte", set(directory.iterdir()) == set(originals)
          and all(p.read_bytes() == data for p, data in originals.items()))
    link = directory / "lien.txt"
    try:
        link.symlink_to(directory / "absent")
    except OSError:
        print("· lien symbolique impossible ici : cas ignoré")
    else:
        check("nom occupé par un lien cassé", unique_path(link) == directory / "lien (2).txt")
        try:
            fe.rename_pairs([(a, link)])
        except FileExistsError:
            pass
        check("renommage : lien cassé préservé", link.is_symlink() and a.exists())

    join = T["split-file"]
    first = directory / "essai[1].001"
    first.write_bytes(b"abc")
    (directory / "essai[1].003").write_bytes(b"g")
    (directory / "essai[1].autre.002").write_bytes(b"xyz")
    check("recollage : morceau manquant", refused(lambda: join.process(JOB, first, {"mode": "join"}, directory)))
    check("recollage : aucun résultat tronqué", not (directory / "essai[1]").exists())
    second = directory / "essai[1].002"
    second.write_bytes(b"def")
    check("recollage : sélection du .001 obligatoire",
          refused(lambda: join.process(JOB, second, {"mode": "join"}, directory)))
    check("recollage complet", join.process(JOB, first, {"mode": "join"}, directory).read_bytes() == b"abcdefg")

    check("lot combiné vide", refused(lambda: run_batch(JOB, T["zip"], [], {}, directory)))
    check("destination occupée", refused(lambda: run_batch(JOB, T["zip"], [busy], {}, busy)))
    check("lot individuel : destination occupée", refused(lambda: run_batch(JOB, join, [first], {"mode": "join"}, busy)))
    check("destination occupée : refus prévu", not JOB.unexpected)
    with patch("opentoolbox.core.model.tempfile.mkdtemp", side_effect=PermissionError("accès refusé")):
        check("création du dossier de travail refusée", refused(lambda: run_batch(JOB, T["zip"], [busy], {}, directory)))

check("temps : valeurs usuelles", [parse_time(v) for v in ("", "90", "1:30", "00:01:30,5")] == [None, 90, 90, 90.5])
for value in ("nan", "inf", "1e309", "-1", "1:-2", "1:2:3:4", "1:60", "00:61:00"):
    check(f"temps invalide {value}", refused(lambda: parse_time(value)))
with patch("opentoolbox.tools.media.essentiels.probe", return_value={"format": {"duration": 12}}):
    for tid, key in (("media-trim", "end"), ("video-gif", "dur")):
        check(f"{tid} : zéro explicite refusé", refused(lambda: T[tid].process(
            JOB, WORK / "test.mp4", {"start": "0", key: "0"}, WORK)))

unzip = T["unzip"]
z = WORK / "a.zip"
with zipfile.ZipFile(z, "w") as zf:
    zf.writestr("dossier/b.txt", "bonjour")
res = unzip.process(JOB, z, {"pw": ""}, WORK / "out1")
check("zip extrait", (res / "dossier" / "b.txt").read_text(encoding="utf-8") == "bonjour")
xz = WORK / "notes.txt.xz"
xz.write_bytes(lzma.compress(b"x" * 100_000))
res = unzip.process(JOB, xz, {"pw": ""}, WORK / "out2")
check("xz seul extrait", (res / "notes.txt").stat().st_size == 100_000)
evil_tar = WORK / "evil.tar"
with tarfile.open(evil_tar, "w") as tf:
    info = tarfile.TarInfo("../dehors.txt")
    info.size = 1
    tf.addfile(info, __import__("io").BytesIO(b"x"))
(WORK / "out3").mkdir()
check("tar avec « .. » refusé", refused(lambda: unzip.process(JOB, evil_tar, {"pw": ""}, WORK / "out3")))
check("tar avec « .. » : rien écrit dehors", not (WORK / "dehors.txt").exists())
margin = fe.DISK_MARGIN
fe.DISK_MARGIN = 1 << 62  # disque « plein » : toute extraction dépasse
try:
    (WORK / "out4").mkdir()
    check("zip : disque plein refusé", refused(lambda: unzip.process(JOB, z, {"pw": ""}, WORK / "out4")))
    check("xz : disque plein refusé", refused(lambda: unzip.process(JOB, xz, {"pw": ""}, WORK / "out4")))
    check("xz : fichier partiel supprimé", not any(f.is_file() for f in (WORK / "out4").rglob("*")))
finally:
    fe.DISK_MARGIN = margin

# IMC et recette : nombres et textes dans la langue de l'interface
from opentoolbox.i18n import set_language  # noqa: E402

BMI = {"weight": 70, "height": 175, "age": 35, "sex": "f", "activity": 1.375}
set_language("en")
try:
    en = T["bmi"].generate(BMI)
    check("IMC en anglais", en.startswith("BMI: 22.9  (normal weight)") and "1,458 kcal" in en, en[:60])
    check("recette en anglais", T["recipe"].transform("1.3 l milk", {**{o.key: o.default for o in T["recipe"].options}})
          .startswith(("1.9", "1.95", "2 ")), "")
finally:
    set_language("fr")
check("IMC en français", T["bmi"].generate(BMI).startswith("IMC : 22,9  (corpulence normale)"))

# dossier déposé : nombre de fichiers plafonné, avec un message
from opentoolbox.core import widgets as w  # noqa: E402

# Le formulaire ne doit jamais persister de valeur confidentielle dans QSettings.
for _t in T.values():
    options = getattr(_t, "options", [])
    check(f"clés uniques : {_t.id}", len({o.key for o in options}) == len(options))
    passwords = [o.key for o in options if o.kind == "password"]
    if passwords:
        form = w.OptionsForm(options, memory_key=_t.id)
        for key in passwords:
            form.set_value(key, os.urandom(8).hex())
        form._flush()
        check(f"aucun mot de passe mémorisé : {_t.id}", not set(passwords).intersection(prefs().tool_options(_t.id)))
        form.deleteLater()

big = WORK / "gros"
big.mkdir()
for i in range(5):
    (big / f"{i}.txt").write_text("x", encoding="utf-8")
cap = w.MAX_DIR_FILES
w.MAX_DIR_FILES = 3
try:
    fl = w.FileList(("txt",))
    fl.add_paths([big])
    check("dossier déposé plafonné", len(fl.paths()) == 3 and "3" in fl.count_label.text(), fl.count_label.text())
finally:
    w.MAX_DIR_FILES = cap

# annulation : un processus suivi par job.track est arrêté
job = Job(lambda j: None)
proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
with job.track(proc):
    job.cancel()
    try:
        proc.wait(timeout=10)
        check("Job.track : processus arrêté", True)
    except subprocess.TimeoutExpired:
        proc.kill()
        check("Job.track : processus arrêté", False)
check("Job.track : nettoyé", job._proc is None)

# téléchargeur vidéo : réglages de yt-dlp et fichiers temporaires jamais publiés
from opentoolbox.tools.media.essentiels import is_partial_download, ytdlp_options  # noqa: E402

YT = {"mode": "video", "height": 720, "subs": True, "playlist": False}
opts = ytdlp_options(YT, WORK, "/x/ffmpeg")
check("yt-dlp : vidéo fusionnée en MP4", opts["merge_output_format"] == "mp4" and "height<=720" in opts["format"]
      and opts["outtmpl"].startswith(str(WORK)) and opts["noplaylist"] and opts["writesubtitles"])
check("yt-dlp : sans FFmpeg, fichier déjà assemblé", ytdlp_options(YT, WORK, None)["format"] == "b[height<=720]/b")
check("yt-dlp : MP3 sans FFmpeg refusé", refused(lambda: ytdlp_options({**YT, "mode": "mp3"}, WORK, None)))
check("yt-dlp : fichiers partiels reconnus", all(is_partial_download(Path(n)) for n in
      ("v.mp4.part", "v.mp4.ytdl", "v.f137.mp4.part-Frag3", "v.temp.mp4")) and not is_partial_download(Path("v.mp4")))

# Microsoft Office : un document qui charge des ressources extérieures n'est jamais confié à Word (vérifié avec Word :
# modèle distant et image liée téléchargés à l'ouverture, même macros désactivées)
from opentoolbox.tools.documents.office_bridge import remote_resources  # noqa: E402

REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def ooxml(name: str, rels: str) -> Path:
    path = WORK / name
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", "<w:document xmlns:w='urn:w'/>")
        zf.writestr("word/_rels/settings.xml.rels", f"<Relationships>{rels}</Relationships>")
    return path


def raw(name: str, data: bytes) -> Path:
    (WORK / name).write_bytes(data)
    return WORK / name


def odf(name: str, body: str) -> Path:
    with zipfile.ZipFile(WORK / name, "w") as zf:
        zf.writestr("content.xml", f"<c xmlns:xlink='http://www.w3.org/1999/xlink' xmlns:draw='urn:oasis:names:tc:opendocument:xmlns:drawing:1.0' xmlns:text='urn:oasis:names:tc:opendocument:xmlns:text:1.0'>{body}</c>")
    return WORK / name


SUSPECTS = {
    "modèle distant (docx)": ooxml("t.docx", f'<Relationship Id="a" Type="{REL}attachedTemplate" Target="\\\\srv\\x.dotm" TargetMode="External"/>'),
    "image liée (docx)": ooxml("i.docx", f'<Relationship Id="a" Type="{REL}image" Target="http://x/p.png" TargetMode="External"/>'),
    "objet OLE lié (Follina)": ooxml("o.docx", f'<Relationship Id="a" Type="{REL}oleObject" Target="mhtml:http://x/!" TargetMode="External"/>'),
    "modèle distant (rtf)": raw("t.rtf", b"{\\rtf1{\\*\\template http://x/t.dotm}a}"),
    "champ INCLUDEPICTURE (rtf)": raw("f.rtf", b'{\\rtf1{\\field{\\*\\fldinst INCLUDEPICTURE "http://x/p"}}}'),
    "adresse dans un .doc (UTF-16)": raw("b.doc", b"\xd0\xcf\x11\xe0" + "\\\\srv\\t.dot".encode("utf-16-le")),
    "image liée (odt)": odf("i.odt", '<draw:image xlink:href="http://x/p.png"/>'),
    "zip illisible": raw("z.docx", b"PK\x03\x04abime"),
    "image liée, guillemets simples": ooxml("q.docx", f"<Relationship Id='a' Type='{REL}image' Target='http://x/p' TargetMode='External'/>"),
    "image liée, &#69;xternal": ooxml("e2.docx", f'<Relationship Id="a" Type="{REL}image" Target="http://x/p" TargetMode="&#69;xternal"/>'),
    "image liée (odt), guillemets simples": odf("q.odt", "<draw:image xlink:href='http://x/p'/>"),
}
SAINS = {
    "lien hypertexte (docx)": ooxml("h.docx", f'<Relationship Id="a" Type="{REL}hyperlink" Target="https://x" TargetMode="External"/>'),
    "image intégrée (docx)": ooxml("e.docx", f'<Relationship Id="a" Type="{REL}image" Target="media/p.png"/>'),
    "adresse dans un CSV": raw("l.csv", b"site\nhttps://exemple.fr\n"),
    "lien hypertexte (odt)": odf("h.odt", '<text:a xlink:href="https://x">x</text:a>'),
    ".doc sans adresse": raw("s.doc", b"\xd0\xcf\x11\xe0" + "Bonjour".encode("utf-16-le")),
}
for label, path in SUSPECTS.items():
    check(f"Office évité : {label}", remote_resources(path))
for label, path in SAINS.items():
    check(f"Office gardé : {label}", not remote_resources(path))

# 7z et RAR : taille décompressée lue dans « 7z l -slt » avant l'extraction (bombe de décompression)
from opentoolbox.tools.fichiers.essentiels import seven_zip_size  # noqa: E402

_slt = ("Path = a.7z\nType = 7z\nPhysical Size = 512\nHeaders Size = 98\n\n----------\nPath = dossier\nSize = \n"
        "Folder = +\n\nPath = dossier/gros.bin\nSize = 10737418240\nPacked Size = 300\n\nPath = b.txt\nSize = 5\n")
check("7z : taille décompressée", seven_zip_size(_slt) == 10737418245, str(seven_zip_size(_slt)))

# chaque outil a sa propre icône (sinon celle de sa catégorie, identique pour des dizaines d'outils)
from opentoolbox.tools import ICONS, load_all  # noqa: E402

for _t in load_all():
    check(f"icône propre : {_t.id}", bool(getattr(_t, "icon", "") or _t.id in ICONS))
check("id unique", len({t.id for t in load_all()}) == len(load_all()))

for f in failures:
    print(f"✖ {f}")
print("non-régression : " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
sys.exit(1 if failures else 0)
