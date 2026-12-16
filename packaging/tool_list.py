"""Liste des outils générée depuis le code (docs/OUTILS.md) et vérification des nombres annoncés dans le README.

    python packaging/tool_list.py           # réécrit docs/OUTILS.md
    python packaging/tool_list.py --check   # CI : échoue si docs/OUTILS.md ou les nombres du README sont périmés

Les nombres vérifiés dans le README : le total (« 240 outils », plusieurs fois), celui de chaque catégorie
(« <b>📄 PDF</b> — 40 outils »), celui des outils exposés au serveur MCP (« 191 outils exposés »), et ceux des
outils hors ligne et en ligne (« 247 des 251 outils fonctionnent sans Internet », « Les 4 outils qui ont besoin
d'Internet »), d'après Tool.online.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from opentoolbox.core import BatchTool, headless_qt_env  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])

from opentoolbox.tools import CATEGORIES, load_all  # noqa: E402
from opentoolbox.tools.texte.essentiels import GeneratorTool, TransformTool  # noqa: E402

DOC = ROOT / "docs" / "OUTILS.md"
README = ROOT / "README.md"
# libellé du README quand il diffère de la catégorie
README_LABEL = {"Texte et développement": "Texte et dév."}


def cell(s: str) -> str:
    return " ".join(s.split()).replace("|", "\\|")


def render(tools) -> str:
    out = ["# Liste des outils", "",
           "<!-- Fichier généré par packaging/tool_list.py depuis le code : ne pas modifier à la main. -->", "",
           f"OpenToolbox compte **{len(tools)} outils**. La colonne MCP indique ceux qu'une IA peut appeler par le "
           "serveur MCP (outils sans page interactive ; « Aide › Connecter à une IA »). La colonne 🌐 indique ceux "
           f"qui ont besoin d'Internet ({sum(bool(t.online) for t in tools)}) ; tous les autres fonctionnent hors "
           "ligne, ce que vérifie `tests/offline_test.py`, réseau coupé.", ""]
    for cat, icon in CATEGORIES:
        mine = [t for t in tools if t.category == cat]
        out += [f"## {icon} {cat} ({len(mine)})", "", "| Outil | Identifiant | Description | MCP | 🌐 |",
                "|---|---|---|---|---|"]
        for t in mine:
            net = f"🌐 {cell(t.online)}" if t.online else ""
            out.append(f"| {cell(t.name)} | `{t.id}` | {cell(t.description)} | {'✓' if mcp_tool(t) else ''} | {net} |")
        out.append("")
    return "\n".join(out)


def mcp_tool(t) -> bool:
    return isinstance(t, (BatchTool, TransformTool, GeneratorTool)) and not getattr(t, "mcp_exclude", False)


def readme_errors(tools) -> list[str]:
    text = README.read_text(encoding="utf-8")
    errors = []
    total = len(tools)
    mcp = sum(mcp_tool(t) for t in tools)
    online = sum(bool(t.online) for t in tools)
    for m in re.finditer(r"(\d+) des (\d+) outils fonctionnent sans Internet", text):
        if (int(m.group(1)), int(m.group(2))) != (total - online, total):
            line = text[: m.start()].count("\n") + 1
            errors.append(f"README.md:{line} : « {m.group(0)} » au lieu de {total - online} des {total}")
    for m in re.finditer(r"(\d+) outils qui ont besoin d'Internet", text):
        if int(m.group(1)) != online:
            line = text[: m.start()].count("\n") + 1
            errors.append(f"README.md:{line} : « {m.group(0)} » au lieu de {online}")
    if not re.search(r"\d+ des \d+ outils fonctionnent sans Internet", text):
        errors.append("README.md : « N des T outils fonctionnent sans Internet » introuvable")
    for m in re.finditer(r"(\d+) outils( exposés)?(?! qui ont besoin)", text):
        n = int(m.group(1))
        line = text[: m.start()].count("\n") + 1
        before = text[text.rfind("\n", 0, m.start()) + 1: m.start()]
        if "<summary>" in before or before.endswith("que "):
            continue  # nombre d'une catégorie (vérifié plus bas) ; « n'expose que 3 outils » (mode compact)
        want = mcp if m.group(2) else total
        if n != want:
            errors.append(f"README.md:{line} : « {m.group(0)} » au lieu de {want}")
    for cat, _ in CATEGORIES:
        label = README_LABEL.get(cat, cat)
        m = re.search(rf"<b>[^<]*{re.escape(label)}</b> — (\d+) outils", text)
        n = sum(t.category == cat for t in tools)
        if not m:
            errors.append(f"README.md : catégorie « {label} » introuvable dans « Les outils »")
        elif int(m.group(1)) != n:
            line = text[: m.start()].count("\n") + 1
            errors.append(f"README.md:{line} : {label} — {m.group(1)} outils au lieu de {n}")
    return errors


def main() -> int:
    tools = load_all()
    doc = render(tools) + "\n"
    if "--check" not in sys.argv:
        DOC.write_text(doc, encoding="utf-8", newline="\n")
        print(f"{DOC.relative_to(ROOT)} : {len(tools)} outils")
        errors = readme_errors(tools)
    else:
        current = DOC.read_text(encoding="utf-8").replace("\r\n", "\n") if DOC.exists() else ""
        errors = readme_errors(tools)
        if current != doc:
            errors.insert(0, "docs/OUTILS.md est périmé : lancez « python packaging/tool_list.py » et validez le résultat")
    for e in errors:
        print(f"✖ {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
