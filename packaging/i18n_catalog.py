"""Catalogue des traductions (opentoolbox/i18n/<langue>.json) : textes à traduire, vérification, textes oubliés.

    python packaging/i18n_catalog.py --update       # ajoute les textes nouveaux (vides), retire ceux disparus
    python packaging/i18n_catalog.py --check        # CI : échoue si un texte manque, est en trop ou abîmé
    python packaging/i18n_catalog.py --missing      # textes pas encore traduits (vides)
    python packaging/i18n_catalog.py --report       # textes français du code qui ne passent pas par tr()
    python packaging/i18n_catalog.py --report --loose   # idem, avec les mots isolés (« Coller »), plus bavard

Les textes à traduire sont :
- le premier argument de chaque appel tr("…") ou N_("…") (texte littéral) dans le code de l'application ;
- les attributs des outils (nom, description, mots-clés, libellés…) et de leurs options (libellé, choix, aide…),
  lus sur les outils chargés ;
- les catégories (tools.CATEGORIES).
Le serveur MCP (mcp_server.py) reste en français : il n'est pas parcouru.
"""
from __future__ import annotations

import ast
import json
import os
import re
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "opentoolbox"
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# fichiers jamais traduits : protocole pour les IA, empreintes
SKIP_FILES = {"mcp_server.py", "checksums.py"}
LANGS = ("en",)


def source_files() -> list[Path]:
    return sorted(p for p in PKG.rglob("*.py") if p.name not in SKIP_FILES and "__pycache__" not in p.parts)


def tr_calls(tree: ast.AST):
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("tr", "N_") and n.args:
            yield n


def code_keys() -> dict[str, str]:
    """Texte → premier emplacement (fichier:ligne) des appels tr("…")."""
    keys: dict[str, str] = {}
    for p in source_files():
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in tr_calls(tree):
            a = n.args[0]
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                keys.setdefault(a.value, f"{p.relative_to(ROOT)}:{n.lineno}")
    return keys


def tool_keys() -> dict[str, str]:
    from opentoolbox.core import headless_qt_env

    headless_qt_env()
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from opentoolbox.i18n import OPT_ATTRS, is_text, set_language, tool_attrs

    set_language("fr")  # textes source
    from opentoolbox.tools import CATEGORIES, load_all

    keys: dict[str, str] = {}
    for cat, _ in CATEGORIES:
        keys.setdefault(cat, "tools.CATEGORIES")
    for t in load_all():
        where = f"outil {t.id}"
        for a in (*tool_attrs(t), "keywords"):
            v = getattr(t, a, None)
            if isinstance(v, str) and v.strip():
                keys.setdefault(v, where)
        for o in ([] if getattr(t, "french_only", False) else getattr(t, "options", None) or []):
            for a in OPT_ATTRS:
                v = getattr(o, a)
                if isinstance(v, str) and v.strip():
                    keys.setdefault(v, where)
            if o.kind == "str" and is_text(o.default):
                keys.setdefault(o.default, where)
            for c in o.choices or []:
                lab = c[1] if isinstance(c, tuple) else c
                if isinstance(lab, str) and lab.strip() and re.search(r"[^\W\d_]", lab):
                    keys.setdefault(lab, where)
    return keys


def all_keys() -> dict[str, str]:
    keys = tool_keys()
    for k, v in code_keys().items():
        keys.setdefault(k, v)
    return keys


def fields(s: str) -> list[str]:
    try:
        return sorted(f for _, f, _, _ in string.Formatter().parse(s) if f is not None)
    except ValueError:
        return ["<accolade isolée>"]


def load(lang: str) -> dict[str, str]:
    p = PKG / "i18n" / f"{lang}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save(lang: str, data: dict[str, str]) -> None:
    p = PKG / "i18n" / f"{lang}.json"
    p.write_text(json.dumps(dict(sorted(data.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def problems(lang: str, keys: dict[str, str], cat: dict[str, str]) -> list[str]:
    out = []
    formatted = set()
    for p in source_files():  # textes passés à tr() avec des champs : leurs {…} doivent être recopiés
        for n in tr_calls(ast.parse(p.read_text(encoding="utf-8"))):
            if n.keywords and isinstance(n.args[0], ast.Constant):
                formatted.add(n.args[0].value)
    for k in keys:
        if k not in cat:
            out.append(f"{lang} : texte absent du catalogue ({keys[k]}) : {k!r}")
        elif not cat[k]:
            out.append(f"{lang} : pas encore traduit ({keys[k]}) : {k!r}")
        elif k in formatted and fields(k) != fields(cat[k]):
            out.append(f"{lang} : champs {{…}} différents : {k!r} → {cat[k]!r}")
    for k in cat:
        if k not in keys:
            out.append(f"{lang} : texte qui n'existe plus dans le code : {k!r}")
    return out


# --------------------------------------------------------------------------- textes oubliés

FRENCH = re.compile(r"[àâçéèêëîïôûùüÿœÀÂÇÉÈÊËÎÏÔÛÙÜŸŒ]|(?i:\b(?:le|la|les|des|du|un|une|et|ou|pour|avec|sans|dans|"
                    r"sur|est|aucun|aucune|votre|vos|fichiers?|dossiers?|choisir|ouvrir|enregistrer|copier|annuler)\b)")
MARKUP_ONLY = re.compile(r"^[\s\W]*$")


LOOSE = re.compile(r"^[A-ZÉÀ][a-zà-ÿ]{2,}|[A-Za-z]{2,} [A-Za-z]{2,}")


# appels dont les textes ne s'affichent pas (noms d'objets, styles, raccourcis…)
NOT_TEXT = {"setObjectName", "setProperty", "setStyleSheet", "value", "setValue", "get", "startswith", "endswith",
            "replace", "split", "join", "strip", "encode", "decode", "setData", "findText"}


def report(loose: bool = False) -> list[str]:
    """Textes d'allure française hors de tr() (hors docstrings et attributs des outils, traduits au chargement)."""
    from opentoolbox.i18n import OPT_ATTRS, TOOL_ATTRS

    tool_attrs = {*TOOL_ATTRS, "keywords", "category", "id", "CAT"}
    out = []
    for p in source_files():
        src = p.read_text(encoding="utf-8")
        tree = ast.parse(src)
        lines = src.splitlines()
        inside: set[int] = set()  # nœuds dans tr(), Opt(…), docstrings, attributs d'outil
        for n in ast.walk(tree):
            skip = None
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("tr", "N_", "Opt"):
                skip = n
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in NOT_TEXT:
                skip = n
            elif isinstance(n, ast.Compare):
                skip = n
            elif isinstance(n, ast.Subscript):
                skip = n.slice
            elif isinstance(n, ast.Dict):
                inside.update(id(x) for k in n.keys if k is not None for x in ast.walk(k))
            elif isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
                skip = n
            elif isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in tool_attrs for t in n.targets):
                skip = n
            if skip is not None:
                inside.update(id(x) for x in ast.walk(skip))
        for n in ast.walk(tree):
            if id(n) in inside:
                continue
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                text = n.value
            elif isinstance(n, ast.JoinedStr):
                inside.update(id(x) for x in ast.walk(n))
                text = "".join(v.value for v in n.values if isinstance(v, ast.Constant))
            else:
                continue
            if not (FRENCH.search(text) or (loose and LOOSE.search(text))) or "i18n: source" in (lines[n.lineno - 1] if n.lineno <= len(lines) else ""):
                continue
            out.append(f"{p.relative_to(ROOT)}:{n.lineno}: {text[:100]!r}")
    _ = OPT_ATTRS
    return out


def main() -> int:
    args = set(sys.argv[1:])
    if "--report" in args:
        r = report("--loose" in args)
        print("\n".join(r))
        print(f"{len(r)} texte(s) français hors de tr()", file=sys.stderr)
        return 0
    keys = all_keys()
    rc = 0
    for lang in LANGS:
        cat = load(lang)
        if "--update" in args:
            new = {k: cat.get(k, "") for k in keys}
            save(lang, new)
            print(f"{lang} : {len(new)} textes, {sum(1 for v in new.values() if not v)} à traduire, "
                  f"{len(set(cat) - set(keys))} retirés")
        elif "--missing" in args:
            for k, v in sorted(keys.items(), key=lambda kv: kv[1]):
                if not cat.get(k):
                    print(json.dumps({k: ""}, ensure_ascii=False)[1:-1] + f"  # {v}")
        else:
            pb = problems(lang, keys, cat)
            for line in pb:
                print(line)
            if pb:
                rc = 1
            else:
                print(f"{lang} : {len(keys)} textes, catalogue complet")
    return rc


if __name__ == "__main__":
    sys.exit(main())
