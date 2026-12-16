"""Preuve du « tout en local » : avec le réseau coupé, chaque outil qui ne déclare pas avoir besoin d'Internet
(Tool.online) fonctionne, et aucun n'essaie de se connecter.

    python tests/offline_test.py                          depuis les sources (composants installés sur ce poste)
    python tests/offline_test.py --app dist/OpenToolbox   avec les composants et modèles d'une version compilée
    python tests/offline_test.py --strict ...             CI : réseau isolé obligatoire, aucun outil sauté faute
                                                          de composant

Réseau coupé de deux façons :
- sous Linux, le test se relance dans un espace réseau vide (unshare -rn) : ni Python ni les programmes lancés
  (FFmpeg, LibreOffice, Tesseract…) n'ont de réseau, pas même une adresse locale ;
- partout, toute connexion ouverte depuis Python (socket, résolution de noms) échoue et est notée, avec l'outil
  qui l'a demandée : une seule tentative fait échouer le test, même si l'outil a ensuite réussi.

Trois passages, comme un utilisateur : chaque outil lancé sur des fichiers d'essai (smoke_test), chaque page
interactive construite puis remplie (pages_test), puis la fenêtre principale ouverte sur chaque outil.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISOLATED = "OTB_OFFLINE_NETNS"


def reexec_isolated() -> int | None:
    """Sous Linux, relance ce test dans un espace réseau vide ; None si c'est impossible (ou déjà fait)."""
    if not sys.platform.startswith("linux") or os.environ.get(ISOLATED) or not shutil.which("unshare"):
        return None
    if subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode != 0:
        return None  # espaces de noms non autorisés pour un utilisateur sur ce système
    env = {**os.environ, ISOLATED: "1"}
    return subprocess.run(["unshare", "-rn", sys.executable, *sys.argv], env=env).returncode


def args() -> tuple[Path | None, bool]:
    a = sys.argv[1:]
    app = Path(a[a.index("--app") + 1]).resolve() if "--app" in a else None
    return app, "--strict" in a


APP, STRICT = args()
if APP:  # composants livrés (bin, tessdata, libreoffice, models) pris dans la version compilée
    res = APP / "Contents" / "Resources" if APP.suffix == ".app" else APP
    if not res.is_dir():
        sys.exit(f"dossier introuvable : {res}")
    os.environ["OPENTOOLBOX_RESOURCES"] = str(res)

if __name__ == "__main__":
    code = reexec_isolated()
    if code is not None:
        sys.exit(code)
    if STRICT and sys.platform.startswith("linux") and not os.environ.get(ISOLATED):
        sys.exit("✖ --strict : impossible d'isoler le réseau (unshare -rn refusé) ; test annulé")

# --------------------------------------------------------------------------- réseau coupé dans Python

import socket  # noqa: E402

attempts: list[str] = []
current = ["(démarrage)"]
INET = (socket.AF_INET, socket.AF_INET6)


def _where() -> str:
    frames = [f for f in traceback.extract_stack()[:-2] if "opentoolbox" in f.filename and "tests" not in f.filename]
    f = frames[-1] if frames else traceback.extract_stack()[-3]
    return f"{Path(f.filename).name}:{f.lineno}"


def _note(what: str) -> None:
    attempts.append(f"{current[0]} : {what} ({_where()})")
    print(f"✖ connexion tentée par {attempts[-1]}", flush=True)


def _guard(orig):
    def wrapper(self, address, *a, **k):
        if self.family in INET:
            _note(f"connexion à {address!r}")
            raise OSError(101, "réseau coupé (tests/offline_test.py)")
        return orig(self, address, *a, **k)
    return wrapper


def _refuse(name):
    def wrapper(host, *a, **k):
        if host not in (None, "", "localhost", "127.0.0.1", "::1"):
            _note(f"{name}({host!r})")
        raise socket.gaierror(socket.EAI_NONAME, "réseau coupé (tests/offline_test.py)")
    return wrapper


socket.socket.connect = _guard(socket.socket.connect)  # type: ignore[method-assign]
socket.socket.connect_ex = _guard(socket.socket.connect_ex)  # type: ignore[method-assign]
socket.getaddrinfo = _refuse("getaddrinfo")  # type: ignore[assignment]
socket.gethostbyname = _refuse("gethostbyname")  # type: ignore[assignment]

# --------------------------------------------------------------------------- application hors écran

sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(errors="replace")  # type: ignore[union-attr]

from opentoolbox.core import headless_qt_env  # noqa: E402

headless_qt_env()
from PySide6.QtCore import QSettings  # noqa: E402

SETTINGS = tempfile.mkdtemp(prefix="otb-offline-settings-")  # préférences de l'utilisateur jamais touchées
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, SETTINGS)
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
app.setOrganizationName("OpenToolbox-tests")
app.setApplicationName("OpenToolbox-tests")

import pages_test  # noqa: E402
import smoke_test  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402

TOOLS = load_all()
ONLINE = {t.id: t.online for t in TOOLS if t.online}
HARDWARE = {"webcam", "mic-test", "speaker-test", "screen-record", "dictaphone", "keyboard-test", "screen-tests"}


def on_tool(tid: str) -> None:
    current[0] = tid


def window_pass(errors: list[str]) -> int:
    """La fenêtre principale ouverte sur chaque outil (sauf ceux qui allument webcam, micro, écran)."""
    from opentoolbox import app as appmod

    old_hook = sys.excepthook
    sys.excepthook = lambda t, v, tb: errors.append(f"{current[0]} : {''.join(traceback.format_exception(t, v, tb))[-800:]}")
    try:
        current[0] = "(fenêtre principale)"
        w = appmod.MainWindow()
        w.show()
        app.processEvents()
        n = 0
        for t in TOOLS:
            if t.id in ONLINE or t.id in HARDWARE:
                continue
            current[0] = t.id
            w.open_tool(t)
            app.processEvents()
            n += 1
        w.go_home()
        app.processEvents()
        w.close()
        return n
    finally:
        sys.excepthook = old_hook


def main() -> int:
    isolated = bool(os.environ.get(ISOLATED))
    print(f"Réseau : {'espace réseau vide (unshare -rn) + ' if isolated else ''}connexions Python bloquées")
    print(f"Composants : {os.environ.get('OPENTOOLBOX_RESOURCES') or 'ceux de ce poste'}")
    print(f"Outils en ligne (non testés ici) : {', '.join(f'{k} ({v})' for k, v in ONLINE.items())}\n")
    if isolated:  # l'isolement doit être réel : même une connexion directe, hors de Python, est impossible
        r = subprocess.run([sys.executable, "-I", "-c", "import socket; socket.create_connection(('1.1.1.1', 443), 3)"],
                           capture_output=True)
        if r.returncode == 0:
            print("✖ l'espace réseau isolé a encore accès à Internet")
            return 1
    current[0] = "(essai volontaire du blocage)"
    try:  # le filet doit être armé : une connexion depuis Python est refusée et notée
        import urllib.request

        urllib.request.urlopen("https://example.org", timeout=3)  # noqa: S310
    except OSError:
        pass
    if not attempts:
        print("✖ le blocage des connexions Python ne fonctionne pas")
        return 1
    print("✔ blocage vérifié : la connexion d'essai ci-dessus a été refusée et notée\n")
    attempts.clear()

    counts, failures, ignored = smoke_test.run(skip=set(ONLINE), on_tool=on_tool)
    pages_test.errors.clear()
    pages_test.skipped.clear()
    pages, checks = pages_test.run(skip=set(ONLINE), on_tool=on_tool)
    window_errors: list[str] = []
    opened = window_pass(window_errors)

    missing = {k: v for k, v in ignored.items() if v.startswith("composant absent")}
    offline = len(TOOLS) - len(ONLINE)
    print("\n" + "-" * 70)
    print(f"{len(TOOLS)} outils, dont {len(ONLINE)} ont besoin d'Internet : {offline} doivent marcher hors ligne")
    print(f"Lancés sur des fichiers d'essai : {counts['ok']} réussis, {counts['refus']} refus attendus, "
          f"{counts['ignoré']} sautés")
    for k, v in ignored.items():
        print(f"   sauté : {k} ({v})")
    print(f"Pages interactives : {pages} construites, {checks} valeurs saisies")
    print(f"Fenêtre principale : {opened} outils ouverts")
    print(f"Connexions tentées : {len(attempts)}")
    problems = ([f"connexion : {a}" for a in attempts] + [f"{tid} : {e}" for tid, e in failures]
                + pages_test.errors + window_errors)
    if STRICT and missing:
        problems += [f"{k} : {v} (--strict : la version compilée doit tout contenir)" for k, v in missing.items()]
    if STRICT:
        problems += [f"page non construite : {s} (--strict)" for s in pages_test.skipped]
    for p in problems:
        print(f"✖ {p[:1500]}")
    print(f"\n{len(problems)} ERREUR(S)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
