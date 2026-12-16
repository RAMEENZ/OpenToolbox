"""Recherche d'outils : sans casse ni accents, tolérante aux fautes de frappe, résultats classés par pertinence.

Sans Qt (tests/search_test.py). Chaque mot de la recherche doit correspondre à un mot de l'outil :
mot identique > début de mot > contenu dans un mot > mot proche (une faute de frappe, deux pour un mot long).
Un mot trouvé dans le nom compte plus que dans les mots-clés, puis la catégorie, puis la description.
"""
from __future__ import annotations

import re
from functools import lru_cache

from .core import Tool, fold
from .i18n import tr

_WORD = re.compile(r"[^\W_]+")  # lettres et chiffres (fold a déjà retiré les accents)

# (attribut, poids) : le nom pèse le plus
_FIELDS = (("name", 3.0), ("keywords", 2.0), ("category", 1.5), ("id", 1.0), ("description", 1.0))


# mots interchangeables dans une recherche (« enlever le fond » trouve « supprimer l'arrière-plan »)
_SYNONYMS = [
    "enlever supprimer retirer effacer remove delete erase",
    "fusionner combiner assembler joindre rassembler merge combine join",
    "compresser reduire alleger optimiser compress shrink",
    "decouper couper diviser scinder separer split cut",
    "convertir transformer convert",
    "agrandir upscale enlarge",
    "fond arriere background",
    "photo image picture",
    "son audio sound",
    "film video movie",
    "texte text",
    "traduire translate",
    "proteger chiffrer protect encrypt",
]
SYNONYMS: dict[str, tuple[str, ...]] = {}
for _group in _SYNONYMS:
    for _w in _group.split():
        SYNONYMS[_w] = tuple(x for x in _group.split() if x != _w)


# mots ignorés dans une recherche (sauf si elle n'a que ceux-là)
STOPWORDS = frozenset("le la les l un une des de du d et ou en au aux a mon ma mes son sa ses pour sur avec dans "
                      "the an of to for in on my with and or".split())


def words(text: str) -> list[str]:
    return _WORD.findall(fold(text))


def query_words(query: str) -> list[str]:
    ws = words(query)
    return [w for w in ws if w not in STOPWORDS] or ws


def _within(a: str, b: str, k: int) -> bool:
    """Distance de Damerau-Levenshtein (inversion de deux lettres comprise) au plus k."""
    if abs(len(a) - len(b)) > k:
        return False
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            c = min(prev[j - 1] + (a[i - 1] != b[j - 1]), prev[j] + 1, cur[j - 1] + 1)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                c = min(c, prev2[j - 2] + 1)
            cur[j] = c
        if min(cur) > k:
            return False
        prev2, prev = prev, cur
    return prev[-1] <= k


@lru_cache(maxsize=100_000)
def quality(w: str, t: str) -> float:
    """Ressemblance entre un mot cherché w et un mot t de l'outil, de 0 (rien à voir) à 1 (identiques)."""
    if t == w:
        return 1.0
    if t.startswith(w):
        return 0.85
    if len(w) >= 3 and w in t:
        return 0.55
    if len(w) < 4 or len(t) < 3 or (w[0] != t[0] and w[1] != t[1]):  # fautes sur les 2 premières lettres : trop loin
        return 0.0
    k = 1 if len(w) <= 6 else 2
    if _within(w, t, k) or (len(t) > len(w) and _within(w, t[:len(w)], k)):  # mot entier ou début de mot
        return 0.45
    return 0.0


@lru_cache(maxsize=2048)
def _fields(tool_id: str, texts: tuple[str, ...]) -> tuple[tuple[float, frozenset[str]], ...]:
    return tuple((weight, frozenset(words(text))) for (_, weight), text in zip(_FIELDS, texts))


def _texts(tool: Tool) -> tuple[str, ...]:
    out = []
    for attr, _ in _FIELDS:
        v = getattr(tool, attr)
        out.append(f"{v} {tr(v)}" if attr == "category" else v)  # catégorie : en français et traduite
    return tuple(out)


def _best(w: str, fields) -> float:
    return max((weight * quality(w, t) for weight, toks in fields for t in toks), default=0.0)


def score(tool: Tool, query: str) -> float:
    """Pertinence de l'outil pour la recherche ; 0 : ne correspond pas. Recherche vide : 1 pour tous."""
    qs = query_words(query)
    if not qs:
        return 1.0
    fields = _fields(tool.id, _texts(tool))
    total = 0.0
    for w in qs:
        best = _best(w, fields)
        for alt in SYNONYMS.get(w, ()):  # un synonyme compte un peu moins que le mot lui-même
            best = max(best, 0.8 * _best(alt, fields))
        if best == 0:
            return 0.0
        total += best
    name = " ".join(words(tool.name))
    phrase = " ".join(words(query))
    if name.startswith(phrase):
        total += 2
    elif phrase in name:
        total += 1
    return total


def matches(tool: Tool, query: str) -> bool:
    return score(tool, query) > 0


def rank(tools: list[Tool], query: str) -> list[Tool]:
    """Outils qui correspondent, du plus pertinent au moins pertinent (à égalité : ordre d'origine)."""
    scored = [(score(t, query), i, t) for i, t in enumerate(tools)]
    return [t for s, _, t in sorted((x for x in scored if x[0] > 0), key=lambda x: (-x[0], x[1]))]
