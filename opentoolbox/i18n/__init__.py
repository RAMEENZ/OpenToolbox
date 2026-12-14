"""Traduction de l'interface.

Le français est la langue source : le code est écrit en français et chaque texte affiché passe par tr(). Une autre
langue est un fichier <code>.json (texte français → traduction) dans ce dossier, sans toucher au code :

    tr("Lancer")                                    → « Run » en anglais
    tr("{n} fichier(s) traité(s)", n=len(paths))    → les champs {…} sont remplis après traduction

Une constante définie à l'importation est marquée par N_("…") (collectée, pas traduite) et traduite là où elle
s'affiche : tr(CONSTANTE).

Les attributs des outils (nom, description, options…) sont traduits une seule fois au chargement
(translate_tool, appelé par tools.load_all) : les outils les déclarent en français, sans tr().

La langue est choisie dans les préférences et s'applique au redémarrage. Seule l'interface appelle
init_language() : le serveur MCP et les tests restent en français (langue source), quelle que soit la préférence.
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

SOURCE = "fr"
# code → nom de la langue dans cette langue (affiché tel quel dans le choix de la langue)
LANGUAGES = {"fr": "Français", "en": "English"}

_DIR = Path(__file__).resolve().parent
_lang = SOURCE
_catalog: dict[str, str] = {}


def catalog_path(lang: str) -> Path:
    return _DIR / f"{lang}.json"


def load_catalog(lang: str) -> dict[str, str]:
    """Traductions d'une langue (vide pour le français ou si le fichier manque ou est abîmé)."""
    if lang == SOURCE:
        return {}
    try:
        data = json.loads(catalog_path(lang).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str) and v}


def set_language(lang: str) -> str:
    """Change la langue du processus ; une langue inconnue revient au français. Renvoie la langue retenue."""
    global _lang, _catalog
    _lang = lang if lang in LANGUAGES else SOURCE
    _catalog = load_catalog(_lang)
    return _lang


def language() -> str:
    return _lang


def saved_language() -> str:
    """Langue enregistrée dans les préférences (français par défaut)."""
    from PySide6.QtCore import QSettings

    lang = QSettings().value("language", SOURCE, type=str)
    return lang if lang in LANGUAGES else SOURCE


def init_language() -> str:
    """Au démarrage de l'interface (après QApplication.setOrganizationName) : langue des préférences. Hors français,
    dates et nombres des champs Qt suivent la langue de l'interface, pas celle du système."""
    lang = set_language(saved_language())
    if lang != SOURCE:
        from PySide6.QtCore import QLocale

        QLocale.setDefault(QLocale(lang))
    return lang


def tr(text: str, /, **fields) -> str:
    """Texte dans la langue choisie (le texte français s'il n'est pas traduit), champs {…} remplis ensuite."""
    s = _catalog.get(text, text) if _catalog else text
    if fields:
        try:
            return s.format(**fields)
        except (KeyError, IndexError, ValueError, AttributeError):
            return text.format(**fields)  # traduction abîmée (champ mal recopié) : le texte d'origine
    return s


def num(s: str) -> str:
    """Nombre formaté par Python (« 1,234.5 ») écrit à la française (« 1 234,5 ») si l'interface est en français."""
    return s.replace(",", " ").replace(".", ",") if _lang == SOURCE else s


def N_(text: str) -> str:
    """Marque un texte à traduire sans le traduire : pour une constante de module ou de classe, évaluée à
    l'importation (avant le choix de la langue). On la traduit là où elle s'affiche : tr(CONSTANTE)."""
    return text


# --------------------------------------------------------------------------- outils

# attributs texte des outils traduits au chargement (s'ils existent sur l'outil)
TOOL_ATTRS = ("name", "description", "run_label", "drop_text", "input_label", "output_label", "placeholder")
OPT_ATTRS = ("label", "suffix", "placeholder", "help", "file_filter")


def tool_attrs(tool) -> tuple[str, ...]:
    """Attributs à traduire : nom et description seulement pour un outil propre à la France (french_only), dont la
    page reste en français (barèmes, mentions légales) ; on le trouve quand même en cherchant dans l'autre langue."""
    return ("name", "description") if getattr(tool, "french_only", False) else TOOL_ATTRS


def is_text(v) -> bool:
    """Valeur par défaut d'une option texte à traduire (« Mes photos »), pas un modèle technique (« {n} »)."""
    import re

    return isinstance(v, str) and bool(re.search(r"[^\W\d_]{2,}", v))


def translate_opt(o):
    changes: dict[str, object] = {a: tr(getattr(o, a)) for a in OPT_ATTRS if getattr(o, a)}
    if o.kind == "str" and is_text(o.default):
        changes["default"] = tr(o.default)
    if o.choices:
        changes["choices"] = [(c[0], tr(c[1])) if isinstance(c, tuple) else (c, tr(str(c))) for c in o.choices]
    return dataclasses.replace(o, **changes)


def translate_tool(tool) -> None:
    """Traduit les textes d'un outil (sur l'instance, la classe garde le français). Les mots-clés gardent le
    français : la recherche fonctionne dans les deux langues."""
    if not _catalog:
        return
    for a in tool_attrs(tool):
        v = getattr(tool, a, None)
        if isinstance(v, str) and v:
            setattr(tool, a, tr(v))
    kw = getattr(tool, "keywords", "")
    if isinstance(kw, str):
        tool.keywords = f"{kw} {tr(kw)}" if kw and tr(kw) != kw else kw
    opts = getattr(tool, "options", None)
    if isinstance(opts, list) and opts and not getattr(tool, "french_only", False):
        tool.options = [translate_opt(o) for o in opts]
