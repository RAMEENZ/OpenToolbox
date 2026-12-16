"""Pages interactives : chaque page est construite, puis chacun de ses champs reçoit des valeurs extrêmes.

    python tests/pages_test.py            (toutes les pages)
    python tests/pages_test.py loan       (une seule)

Compteurs à leur minimum puis à leur maximum, chaque choix de chaque liste, textes hostiles dans les zones de
saisie. Une exception levée dans une fonction de l'interface (calcul mis à jour en direct…) passe inaperçue dans
l'application (Qt l'affiche seulement dans la console) : ici, elle fait échouer le test (code 1).
Les pages qui utilisent du matériel (webcam, micro, haut-parleurs, écran) ne sont que construites.
Aucun bouton n'est cliqué (actions sur le système, boîtes de dialogue).
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.core import headless_qt_env, headless_qt_fonts  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractSpinBox, QApplication, QComboBox, QDateTimeEdit, QDoubleSpinBox, QLineEdit, QPlainTextEdit, QSpinBox,
    QTextEdit,
)

app = QApplication.instance() or QApplication([])  # déjà créée si importé par offline_test
headless_qt_fonts()

from opentoolbox.core import BatchTool, Tool  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402
from opentoolbox.tools.texte.essentiels import GeneratorTool, TransformTool  # noqa: E402

HARDWARE = {"webcam", "mic-test", "speaker-test", "screen-record", "dictaphone", "keyboard-test", "screen-tests",
            "keep-awake", "tts", "clipboard", "processes"}
TEXTS = ["", " ", "-1", "0", "1e309", "NaN", "abc", "12,5", "99999999999999999999999", "../../etc/passwd",
         "<b>x</b>", "🎉 é ‮", "x" * 5000, "a\x00b", "/" + "x" * 300 + "/" + "y" * 300, "1/0", "((((((((((", "2026-02-30", "25:61"]

errors: list[str] = []
skipped: list[str] = []  # pages remplacées faute de bibliothèque système (offline_test --strict les refuse)
current = [""]


def hook(t, v, tb):
    errors.append(f"{current[0]} : {''.join(traceback.format_exception(t, v, tb))[-1500:]}")
    print(f"✖ {errors[-1]}", flush=True)


sys.excepthook = hook


def pump() -> None:
    app.processEvents()


def fuzz(page) -> int:
    n = 0
    for w in page.findChildren(QAbstractSpinBox):
        if isinstance(w, (QSpinBox, QDoubleSpinBox)):
            for v in (w.minimum(), w.maximum(), w.minimum(), (w.minimum() + w.maximum()) / 2):
                w.setValue(int(v) if isinstance(w, QSpinBox) else v)
                pump()
                n += 1
        elif isinstance(w, QDateTimeEdit):
            for v in (w.minimumDateTime(), w.maximumDateTime()):
                w.setDateTime(v)
                pump()
                n += 1
    for w in page.findChildren(QComboBox):
        for i in range(w.count()):
            w.setCurrentIndex(i)
            pump()
            n += 1
        if w.isEditable():
            for s in TEXTS:
                w.setEditText(s)
                pump()
                n += 1
    for w in page.findChildren(QLineEdit):
        if w.isReadOnly() or isinstance(w.parent(), (QAbstractSpinBox, QComboBox)):
            continue
        for s in TEXTS:
            w.setText(s)
            w.editingFinished.emit()
            w.returnPressed.emit()
            pump()
            n += 1
    for w in page.findChildren(QPlainTextEdit) + page.findChildren(QTextEdit):
        if w.isReadOnly():
            continue
        for s in TEXTS:
            w.setPlainText(s)
            pump()
            n += 1
    return n


def main() -> int:
    pages, checks = run(set(sys.argv[1:]))
    print(f"\n{pages} pages, {checks} changements de valeur, {len(errors)} ERREUR(S)")
    return 1 if errors else 0


def run(only: set[str] = frozenset(), skip: set[str] = frozenset(), on_tool=None) -> tuple[int, int]:  # type: ignore[assignment]
    """Construit et remplit chaque page ; les erreurs vont dans errors. Renvoie (pages, changements de valeur)."""
    pages = checks = 0
    for t in load_all():
        if (only and t.id not in only) or t.id in skip:
            continue
        if on_tool:
            on_tool(t.id)
        if not isinstance(t, Tool) or isinstance(t, (BatchTool, TransformTool, GeneratorTool)):
            continue
        current[0] = t.id
        try:
            page = t.create_widget()
            pump()
            pages += 1
            if t.id not in HARDWARE:
                checks += fuzz(page)
            page.close()
            page.deleteLater()
            pump()
        except ImportError as e:  # bibliothèque système absente (CI Linux sans libva) : page de remplacement
            print(f"(ignoré, bibliothèque absente : {e})", flush=True)
            skipped.append(f"{t.id} : bibliothèque absente ({e})")
        except Exception:  # noqa: BLE001
            hook(*sys.exc_info())
        print(f"· {t.id}", flush=True)
    return pages, checks


if __name__ == "__main__":
    sys.exit(main())
