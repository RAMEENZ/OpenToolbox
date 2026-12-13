"""Interface en anglais : chaque outil se charge, chaque page se construit, et les outils texte tournent avec
leurs réglages par défaut sans exception (champs {…} mal recopiés, valeur de choix traduite par erreur…).

    python tests/i18n_test.py
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.core import headless_qt_env, headless_qt_fonts  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
headless_qt_fonts()

from opentoolbox.i18n import set_language, tr  # noqa: E402

set_language("en")  # avant load_all : les outils sont traduits au chargement

from opentoolbox.core import ToolError  # noqa: E402
from opentoolbox.mcp_server import opt_default  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402
from opentoolbox.tools.texte.essentiels import GeneratorTool, TransformTool  # noqa: E402

SAMPLE = "Hello world! Sample text with accents: é à ç; link https://example.com?utm_source=x.\nLine 2: 42."


def main() -> int:
    errors: list[str] = []
    assert tr("Annuler") == "Cancel", "catalogue anglais non chargé"
    tools = load_all()
    for t in tools:
        try:
            page = t.create_widget()
            app.processEvents()
            page.close()
            page.deleteLater()
            o = {x.key: opt_default(x) for x in getattr(t, "options", [])}
            try:
                if isinstance(t, GeneratorTool):
                    t.generate(o)
                elif isinstance(t, TransformTool):
                    t.transform(SAMPLE, o)
            except ToolError:
                pass  # refus attendu (entrée non adaptée) : le message est traduit, pas une panne
        except ImportError as e:  # bibliothèque système absente (CI Linux sans libva)
            print(f"(ignoré, {t.id} : {e})")
        except Exception:  # noqa: BLE001
            errors.append(f"{t.id} : {traceback.format_exc()[-1200:]}")
            print(f"✖ {errors[-1]}", flush=True)
    print(f"\n{len(tools)} outils en anglais, {len(errors)} ERREUR(S)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
