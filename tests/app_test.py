"""Fenêtre principale : navigation dans tous les outils, recherche, favoris, dépôt de fichiers, dialogues.

    python tests/app_test.py

Préférences isolées dans un dossier temporaire (celles de l'utilisateur ne sont jamais lues ni modifiées) ; aucune
vérification de mise à jour, aucun clic sur une action. Une exception (y compris levée dans une fonction de
l'interface) fait échouer le test (code 1).
"""
from __future__ import annotations

import faulthandler
import sys
import tempfile
import threading
import traceback
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(errors="replace")  # console Windows cp1252 : un emoji ne fait plus planter le test

from opentoolbox.core import headless_qt_env, headless_qt_fonts  # noqa: E402

headless_qt_env()
from PySide6.QtCore import QSettings, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SETTINGS = tempfile.mkdtemp(prefix="otb-app-settings-")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, SETTINGS)
app = QApplication([])
app.setOrganizationName("OpenToolbox-tests")
app.setApplicationName("OpenToolbox-tests")
headless_qt_fonts()

errors: list[str] = []
step = [""]


def hook(t, v, tb):
    errors.append(f"{step[0]} : {''.join(traceback.format_exception(t, v, tb))[-1500:]}")
    print(f"✖ {errors[-1]}", flush=True)


sys.excepthook = hook

# blocage (boîte modale inattendue, boucle infinie) : pile de chaque thread affichée et test arrêté
faulthandler.dump_traceback_later(600, exit=True)


def close_modals():
    """Une boîte modale ouverte par l'interface bloquerait le test (personne pour cliquer) : signalée puis fermée."""
    m = QApplication.activeModalWidget()
    if m is not None:
        txt = getattr(m, "text", lambda: "")() if hasattr(m, "text") else m.windowTitle()
        errors.append(f"{step[0]} : boîte modale inattendue {type(m).__name__} « {str(txt)[:200]} »")
        print(f"✖ {errors[-1]}", flush=True)
        m.close()


watchdog = QTimer()
watchdog.timeout.connect(close_modals)
watchdog.start(300)

from opentoolbox import app as appmod  # noqa: E402
from opentoolbox.core import BatchPage  # noqa: E402
from opentoolbox.theme import prefs  # noqa: E402

HARDWARE = {"webcam", "mic-test", "speaker-test", "screen-record", "dictaphone", "keyboard-test", "screen-tests"}


def run(label, fn):
    step[0] = label
    print(f"· {label}", flush=True)
    try:
        fn()
        app.processEvents()
    except Exception:  # noqa: BLE001
        hook(*sys.exc_info())


def check_palette(w) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from opentoolbox.palette import ROLE, CommandPalette

    opened: list[str] = []

    def palette():
        p = CommandPalette(w, w.tools, lambda t: opened.append(t.id))
        p.show()
        return p

    def rows(p):
        return [d for d in (p.list.item(i).data(ROLE) for i in range(p.list.count())) if d]

    p = palette()
    if not any(kind == "tool" for kind, _ in rows(p)):
        errors.append("palette : rien n'est proposé quand la recherche est vide")
    for q, want in (("conpresser pdf", "pdf-compress"), ("enlever le fond", "remove-bg"), ("fusionner pdf", "pdf-merge")):
        p.deleteLater()
        p = palette()
        QTest.keyClicks(p.edit, q)
        QTest.keyClick(p.edit, Qt.Key.Key_Return)
        QTest.qWait(20)  # l'outil s'ouvre juste après la fermeture de la palette
        if opened[-1:] != [want]:
            errors.append(f"palette : « {q} » + Entrée ouvre {opened[-1:]} au lieu de {want}")
    p.deleteLater()
    p = palette()
    QTest.keyClicks(p.edit, "pdf")
    first = p.list.currentRow()
    QTest.keyClick(p.edit, Qt.Key.Key_Down)
    if p.list.currentRow() != first + 1:
        errors.append("palette : la flèche bas ne descend pas dans la liste")
    p.edit.setText("préférences")
    if not any(kind == "action" for kind, _ in rows(p)):
        errors.append("palette : la commande « Préférences » n'est pas proposée")
    p.edit.setText("zzzzzzzz")
    p.reject()
    p.deleteLater()


def check_mcp_preview(w) -> None:
    from opentoolbox.mcp_dialog import McpDialog, PreviewDialog, preview_text
    from opentoolbox.mcp_server import preview

    for compact in (False, True):
        data = preview(compact)
        text = preview_text(data)
        names = [t["name"] for t in data["tools/list"]["tools"]]
        if not names or any(f"• {n} —" not in text for n in names):
            errors.append("aperçu MCP : un outil exposé manque dans la version lisible")
        PreviewDialog(w, data).deleteLater()
    d = McpDialog(w)
    d.roots.setPlainText(SETTINGS)
    d.save()
    saved = prefs().get("mcp/allowed_roots")
    d.roots.setPlainText("relatif")
    with patch("opentoolbox.mcp_dialog.error") as warning:
        if d.save() or not warning.called or prefs().get("mcp/allowed_roots") != saved:
            errors.append("MCP : un dossier invalide a remplacé la restriction précédente")
    d.roots.clear()
    d.reject()
    d.deleteLater()


def check_invalid_preferences(w) -> None:
    d = appmod.PrefsDialog(w)
    d.mode.setCurrentIndex(1)
    d.root.setText("~otb-inconnu/fichier")
    with patch.object(appmod.QMessageBox, "warning") as warning, patch.object(Path, "expanduser", side_effect=RuntimeError):
        d.save()
        if not warning.called or prefs().get("output/mode", "dated") != "dated":
            errors.append("préférences : enregistrement partiel malgré un chemin invalide")
    d.deleteLater()


def check_dialog_cancel(w) -> None:
    """Un travail qui tarde à s'arrêter doit garder son dialogue parent en vie."""
    from opentoolbox.update_dialog import UpdateDialog

    for dialog in (appmod.ComponentsDialog(w), UpdateDialog(w)):
        release = threading.Event()
        closed = []
        dialog.rejected.connect(lambda: closed.append(True))
        dialog.panel.start(lambda job: release.wait(10))
        job = dialog.panel.job
        try:
            with patch.object(appmod.QMessageBox, "question", return_value=appmod.QMessageBox.StandardButton.Yes):
                dialog.reject()
            if not job.cancelled or closed:
                errors.append(f"{type(dialog).__name__} : fermeture avant la fin de la tâche")
        finally:
            release.set()
            job.wait()
        app.processEvents()
        if not closed:
            errors.append(f"{type(dialog).__name__} : dialogue encore ouvert après annulation")
        dialog.deleteLater()


def main() -> int:
    if not QSettings().fileName().startswith(SETTINGS.replace("\\", "/")) and SETTINGS not in QSettings().fileName():
        print(f"préférences non isolées ({QSettings().fileName()}) : test annulé")
        return 1
    w = appmod.MainWindow()
    w.show()
    suggested: list[list[Path]] = []
    w.suggest = lambda paths: suggested.append(paths)  # la vraie ouvre une boîte de dialogue modale

    # recherche (barre latérale et accueil), avec ouverture du premier résultat
    for q in ["", "pdf", "video", "Vidéo", "  ", "zzzzz", "é", "(", "\\", "*", "🎉", "x" * 500, "pdf fusionner",
              "décou", "CLE USB"]:
        run(f"recherche {q[:20]!r}", lambda q=q: (w.filter(q), w.home.filter(q)))
    run("premier résultat", lambda: (w.filter("compresser"), w.open_first_match()))
    run("premier résultat (accueil)", lambda: (w.home.filter("qr"), w.home.open_first()))
    if appmod.matches(w.tool_by_id("video-convert"), "video") is False:
        errors.append("recherche : « video » ne trouve pas les outils vidéo (accents)")

    # chaque outil ouvert depuis la fenêtre, puis retour à l'accueil
    for t in w.tools:
        if t.id in HARDWARE:
            continue
        run(f"ouvrir {t.id}", lambda t=t: w.open_tool(t))
        if w.current_tool_id() != t.id:
            errors.append(f"ouvrir {t.id} : la page affichée est {w.current_tool_id()!r}")
        run(f"favori {t.id}", lambda: (w.toggle_current_favorite(), w.toggle_current_favorite()))
    run("accueil", w.go_home)
    if prefs().favorites():
        errors.append(f"favoris : basculés deux fois mais restants {prefs().favorites()[:5]}")

    # dépôt de fichiers
    d = Path(tempfile.mkdtemp(prefix="otb-app-drop-"))
    (d / "a.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    (d / "b.JPG").write_bytes(b"")
    (d / "c.inconnu").write_text("x")
    (d / "sous-dossier").mkdir()
    (d / "sous-dossier" / "x.txt").write_text("x")
    for paths in ([d / "a.pdf"], [d / "b.JPG"], [d / "c.inconnu"], [d], [d / "a.pdf", d / "b.JPG"], []):
        run(f"outils compatibles {[p.name for p in paths]}", lambda paths=paths: appmod.compatible_tools(w.tools, paths))
        run(f"dialogue de dépôt {[p.name for p in paths]}", lambda paths=paths: appmod.DropDialog(w, w.tools, paths)
            .deleteLater())
    run("dépôt sur l'accueil", lambda: (w.go_home(), w._dropped([d / "a.pdf"])))
    if not suggested:
        errors.append("dépôt sur l'accueil : aucun outil proposé")
    run("dépôt sur un outil PDF", lambda: (w.open_tool(w.tool_by_id("pdf-merge")), w._dropped([d / "a.pdf"])))
    page = w.page_widget("pdf-merge")
    if isinstance(page, BatchPage) and d / "a.pdf" not in page.files.paths():
        errors.append("dépôt sur « Fusionner des PDF » : le fichier n'a pas été ajouté")
    run("dépôt d'un fichier incompatible sur un outil PDF", lambda: w._dropped([d / "c.inconnu"]))

    # palette de commandes (Ctrl+K) : saisie, flèches, Entrée ; non modale ici (exec bloquerait le test)
    run("palette", lambda: check_palette(w))

    # dialogues (construits puis fermés, sans action)
    for name, make in (("préférences", lambda: appmod.PrefsDialog(w)), ("composants", lambda: appmod.ComponentsDialog(w))):
        run(f"dialogue {name}", lambda make=make: make().reject())
    run("aperçu MCP (ce que l'assistant reçoit)", lambda: check_mcp_preview(w))
    run("dossier de résultats invalide", lambda: check_invalid_preferences(w))
    run("fermeture pendant une installation", lambda: check_dialog_cancel(w))
    run("raccourcis", lambda: None)
    run("fermeture", w.close)
    print(f"\nfenêtre principale : {len(w.tools)} outils parcourus, {len(errors)} ERREUR(S)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
