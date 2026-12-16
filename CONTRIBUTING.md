# Contribuer à OpenToolbox

Merci de vouloir donner un coup de main. OpenToolbox est un projet jeune, mené par une seule personne : un rapport de bug, un test sur votre machine ou un nouvel outil, tout compte. *English version below.*

## Par où commencer

- **Tester** sur votre système (Windows, macOS Apple Silicon, une autre distribution Linux) et dire ce qui ne marche pas.
- **Une faille de sécurité** : pas d'issue publique, voir [SECURITY.md](SECURITY.md).
- **Signaler un bug ou proposer un outil** : [ouvrez une issue](https://github.com/RAMEENZ/OpenToolbox/issues/new). Donnez votre système, la version d'OpenToolbox, les étapes pour reproduire et, si possible, un fichier d'exemple sans données personnelles.
- **Traduire** : le README, ou l'interface dans une nouvelle langue (un fichier `opentoolbox/i18n/<code>.json`, voir les issues [help wanted](https://github.com/RAMEENZ/OpenToolbox/labels/help%20wanted)).
- **Ajouter ou améliorer un outil**.
- Les issues [good first issue](https://github.com/RAMEENZ/OpenToolbox/labels/good%20first%20issue) conviennent pour un premier pas.

Pour un gros changement (nouvelle catégorie, nouvelle langue, refonte d'un module), ouvrez d'abord une issue : on se mettra d'accord avant que vous y passiez du temps.

## Lancer depuis les sources

Python 3.12, avec exactement les versions de la CI (`requirements.lock`) :

```bash
git clone https://github.com/RAMEENZ/OpenToolbox.git && cd OpenToolbox
python -m venv .venv && .venv/bin/pip install --require-hashes -r requirements.lock   # Windows : .venv\Scripts\pip
.venv/bin/pip install --no-deps --no-build-isolation -e .
.venv/bin/python -m opentoolbox
.venv/bin/pip install --require-hashes -r requirements-dev.lock   # ruff, mypy, pip-audit aux versions de la CI
```

Ajouter ou monter une dépendance : modifiez `pyproject.toml`, puis recalculez les verrous avec
[uv](https://docs.astral.sh/uv/) (les versions déjà verrouillées sont gardées) :

```bash
uv pip compile pyproject.toml --extra build --extra heic --universal --generate-hashes --python-version 3.12 -o requirements.lock
uv pip compile requirements-dev.in -c requirements.lock --universal --generate-hashes --python-version 3.12 -o requirements-dev.lock
```

Avec un autre Python (3.13 et plus), `pip install -e ".[heic]"` installe les dernières versions des dépendances :
cela fonctionne en général, mais un écart avec la CI peut alors venir de là. Sous Ubuntu ou Debian, la fenêtre Qt peut demander `libegl1 libxkbcommon-x11-0 libxcb-cursor0` (ce que la CI installe).

## Ajouter un outil

Un outil est une classe enregistrée par `@register` dans `opentoolbox/tools/<catégorie>/`. Quatre formes :

- `BatchTool` : des fichiers en entrée, des options (`Opt`) et une méthode `process()` ;
- `TransformTool` : texte en entrée, résultat mis à jour en direct (`transform()`) ;
- `GeneratorTool` : des options, puis `generate()` (exemple : `UuidGenerator` dans `opentoolbox/tools/texte/essentiels.py`) ;
- `Tool` : une page entièrement personnalisée (`create_widget()`).

Les trois premières sont exposées automatiquement au serveur MCP, et leurs options servent à la fois de formulaire, de schéma JSON pour MCP et de cas de test (`tests/options_test.py`). L'organisation du code et les règles de dépendance sont dans [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Un outil fonctionne hors ligne par défaut. S'il a besoin d'Internet, dites pourquoi dans `online = N_("…")` : il est alors marqué 🌐 dans l'interface et compté à part dans le README. Sinon, `tests/offline_test.py` (lancé réseau coupé à chaque version) échoue à la moindre tentative de connexion.

Avant d'ouvrir une pull request :

1. si l'outil fait des calculs, mettez-les dans des fonctions pures et testez-les avec des valeurs calculées à la main (`tests/calculs_test.py`) ;
2. régénérez la liste des outils : `python packaging/tool_list.py` (la CI lance `--check`) ;
3. lancez les tests ci-dessous ;
4. pour un bug corrigé, ajoutez un cas dans `tests/regress_test.py`.
5. un texte affiché ajouté ou modifié : entourez-le de `tr("…")` (ou `N_("…")` pour une constante de module, traduite à l'affichage), lancez `python packaging/i18n_catalog.py --update` puis complétez sa traduction dans `opentoolbox/i18n/en.json` (la CI lance `--check`).

## Tests

```bash
python tests/run_all.py         # tous les tests, résumé à la fin (ou : run_all.py mcp regress)
pytest -n auto                  # les mêmes avec pytest, en parallèle ; un cas par outil pour les longs tests
pytest -k "pdf-compress"        # un seul outil dans les tests d'options, de fichiers hostiles et de fuzz
python tests/smoke_test.py      # chaque outil avec ses réglages par défaut (ou : smoke_test.py pdf-merge)
python tests/options_test.py    # chaque valeur de chaque option
python tests/regress_test.py    # chaque bug corrigé reste corrigé
python tests/calculs_test.py    # calculs français et du quotidien
```

D'autres tests (`mcp_test`, `edge_test`, `pages_test`, `app_test`, `text_fuzz_test`, `redact_test`, `updater_test`) sont décrits dans [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Sans écran (Linux, serveur), ajoutez `QT_QPA_PLATFORM=offscreen`. La CI lance tous ces tests (sauf `office_links_test`, lancé à la construction d'une version) sur Windows, macOS et Linux à chaque envoi et à chaque pull request, avec `ruff check opentoolbox packaging tests` (règles dans `pyproject.toml`), `mypy` et `pip-audit` (failles connues des dépendances).

Avant chaque commit, `pre-commit install` (une fois) lance d'office ruff et les contrôles de traduction et de liste
des outils (`.pre-commit-config.yaml`). Un changement visible par l'utilisateur s'ajoute à la section « Non publié »
de [CHANGELOG.md](CHANGELOG.md) : c'est elle qui devient la note de version. Couverture des tests :
`pytest -n auto --cov=opentoolbox --cov-report=term-missing:skip-covered`.

## Règles du projet

- Tout est traité en local : aucune connexion réseau que l'utilisateur n'a pas demandée, aucune télémétrie.
- Les fichiers d'origine ne sont jamais modifiés ni écrasés (les résultats passent par un dossier temporaire, puis un nom libre comme `nom (2).pdf`).
- Un composant ou un modèle téléchargé passe par `opentoolbox/checksums.py` : adresse figée et empreinte SHA-256.
- Le code est écrit en français ; l'interface existe en français et en anglais, et tout texte affiché passe par `tr()` (règle 5 ci-dessus). Le serveur MCP et les outils propres à la France restent en français.
- En contribuant, vous acceptez que votre travail soit publié sous la licence MIT du projet, et le
  [code de conduite](CODE_OF_CONDUCT.md).

---

# Contributing (English)

Thanks for helping. OpenToolbox is a young project maintained by one person, so bug reports, testing on your machine and new tools all matter. The code is written in French; the interface is available in French and English.

- **Test** on your OS (Windows, Apple Silicon macOS, other Linux distros) and report what breaks.
- **Open an issue** for bugs and tool ideas. Include your OS, the OpenToolbox version, steps to reproduce and, if you can, a sample file with no personal data.
- **Translate**: the README, or the UI into a new language (one `opentoolbox/i18n/<code>.json` file; see the `help wanted` issues).
- **Add a tool**: a tool is one class registered with `@register` in `opentoolbox/tools/<category>/` (`BatchTool`, `TransformTool`, `GeneratorTool` or a custom `Tool`). The first three show up in the MCP server automatically. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (in French).
- **Run from source**: Python 3.12 with the CI versions: `python -m venv .venv && .venv/bin/pip install --require-hashes -r requirements.lock && .venv/bin/pip install --no-deps --no-build-isolation -e .`, then `.venv/bin/python -m opentoolbox`; dev tools: `.venv/bin/pip install --require-hashes -r requirements-dev.lock` (other Python versions: `pip install -e ".[heic]"`, latest dependency versions).
- **Displayed text**: wrap every new or changed UI string in `tr("…")` (or `N_("…")` for a module-level constant, translated where it is shown), run `python packaging/i18n_catalog.py --update`, then fill in its translation in `opentoolbox/i18n/en.json` (CI runs `--check`).
- **Security issues**: no public issue, see [SECURITY.md](SECURITY.md).
- **Before a pull request**: run `python tests/run_all.py` or `pytest -n auto` (or at least `smoke_test.py` and the tests that touch your change), regenerate the tool list with `python packaging/tool_list.py`, and keep `ruff check opentoolbox packaging tests` clean (rules in `pyproject.toml`). CI runs everything on Windows, macOS and Linux.
- User-visible changes go under "Non publié" in [CHANGELOG.md](CHANGELOG.md) (it becomes the release notes); `pre-commit install` runs ruff and the translation and tool-list checks before each commit.
- For a big change (a new language, a new module), open an issue first so we can agree on the approach.
- Everything stays local: no network access the user did not ask for, no telemetry, and original files are never modified or overwritten.
- By contributing, you agree to license your work under the project's MIT license.
