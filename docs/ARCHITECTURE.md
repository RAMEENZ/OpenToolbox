# Architecture

Vue d'ensemble pour qui veut modifier OpenToolbox. La liste des outils est dans [OUTILS.md](OUTILS.md) (générée).

## Vue d'ensemble

```
opentoolbox/
├── __init__.py         numéro de version (source unique)
├── __main__.py         point d'entrée : interface, ou serveur MCP avec --mcp
├── app.py              fenêtre principale : accueil, recherche, favoris, préférences
├── search.py           recherche d'outils sans Qt : classement, fautes de frappe, synonymes
├── palette.py          recherche rapide Ctrl+K (outils et commandes des menus), sélection « Pour commencer »
├── theme.py            thème clair/sombre, couleurs des catégories, préférences (QSettings)
├── core/               briques communes (tout est réexporté par core/__init__.py)
│   ├── base.py         sans interface : ToolError, chemins, find_exe, ffmpeg_safe, petits utilitaires
│   ├── jobs.py         Job : thread de travail, progression, annulation, lancement de programmes
│   ├── model.py        sans widgets : Opt, Tool, BatchTool, run_batch, publication des fichiers produits
│   └── widgets.py      Qt : formulaire d'options, liste de fichiers, panneau d'exécution, BatchPage
├── tools/              les 251 outils, un sous-paquet par catégorie
│   ├── __init__.py     @register, load_all() (ordre d'affichage), catégories, icônes
│   ├── pdf/ images/ media/ documents/ texte/ fichiers/ systeme/ utilitaires/
│   ├── ai.py           moteur d'IA commun (ONNX, Whisper, traduction) et outils d'IA
│   └── workflow.py     chaînes d'actions (enchaîne les outils déjà enregistrés : chargé en dernier)
├── components.py       FFmpeg, 7-Zip, LibreOffice, langues d'OCR : intégrés, ou installés à la demande
├── ai_models.py        modèles d'IA : intégrés (BUNDLED) ou facultatifs
├── checksums.py        empreinte SHA-256 de chaque fichier téléchargeable, adresses figées, copie de secours
├── updater.py          mise à jour intégrée (signature, mise à jour légère, remplacement au redémarrage)
├── update_dialog.py    fenêtre « Mises à jour » et vérification quotidienne (avec accord)
├── mcp_server.py       serveur MCP (stdio, JSON-RPC) : expose les outils aux assistants IA
└── mcp_dialog.py       fenêtre « Connecter à une IA » : commande à copier, catégories, dossiers autorisés
```

Règle de dépendance : `core` ne connaît aucun outil ; les outils dépendent de `core` et, au besoin, d'autres
outils de leur catégorie (`from .essentiels import …`) ou d'une autre (`from ..pdf.essentiels import …`).
`core/base.py`, `core/jobs.py` et `core/model.py` n'importent aucun widget : le serveur MCP et les tests les
utilisent sans interface.

## Un outil

Un outil est une classe enregistrée par `@register`. Quatre formes :

| Classe | Pour | Exposé au serveur MCP |
|---|---|---|
| `BatchTool` | des fichiers en entrée : options (`Opt`) + `process()`, lots, progression, annulation | oui |
| `TransformTool` | texte → texte, mis à jour en direct (`transform()`) | oui |
| `GeneratorTool` | options → texte (`generate()`) | oui |
| `Tool` | page entièrement personnalisée (`create_widget()`) | non |

`transform()` et `generate()` sont protégés automatiquement (`_Guarded`) : demi-caractères UTF-16 isolés remplacés,
imbrication démesurée refusée par un `ToolError` au lieu d'une `RecursionError`.

Les options déclarées par `Opt` servent trois fois : le formulaire de l'interface, le schéma JSON des paramètres
MCP et les tests automatiques (`tests/options_test.py` essaie chaque valeur de chaque option).

Pour une page personnalisée, gardez les calculs dans des **fonctions pures** au niveau du module (voir
`tools/utilitaires/calculatrices.py` : `loan`, `vat`, `salary`…) et testez-les dans `tests/calculs_test.py`
avec des valeurs calculées à la main ; la page ne fait qu'afficher.

### Langue de l'interface

Le français est la langue source ; `opentoolbox/i18n/en.json` associe chaque texte français à sa traduction. `tr()`
traduit à l'affichage (identité en français), `N_()` marque une constante traduite plus tard, et `load_all()` traduit
une fois les noms, descriptions et options des outils (les valeurs des choix ne changent pas). Les outils propres à la
France (`french_only = True`) gardent leur page en français. Le serveur MCP et les tests restent en français ;
`tests/i18n_test.py` construit chaque page en anglais.

### Exécution d'un lot

`run_batch` (`core/model.py`) est commun à l'interface et au serveur MCP :

1. installe les composants manquants (FFmpeg, LibreOffice…) si l'outil en a besoin ;
2. écrit chaque résultat dans un dossier temporaire caché, à côté de la destination ;
3. le déplace ensuite vers la destination sans jamais écraser un fichier existant (`nom (2).pdf`).

Un traitement interrompu ne laisse donc jamais de fichier à moitié écrit. Une exception inattendue (ni `ToolError`,
ni fichier abîmé) est journalisée comme un échec du fichier, mais aussi conservée dans `job.unexpected` : les
tests échouent dessus, au lieu de la compter comme un refus normal. Les programmes externes passent par
`Job.exec_cmd`, qui gère l'annulation, la progression et `ffmpeg_safe` (FFmpeg ne lit que des fichiers locaux, pas
les adresses que contiendrait une playlist piégée). Un programme lu en flux (`Popen`) s'enregistre avec
`with job.track(proc):` pour être arrêté par l'annulation. Une expression régulière saisie par l'utilisateur passe par
le module `regex` avec `timeout=REGEX_TIMEOUT` (et `TimeoutError` → `ToolError(tr(REGEX_SLOW))`) : `re` peut revenir
en arrière pendant des heures sans pouvoir être interrompu.

## Composants externes

`components.py` cherche d'abord un composant **intégré** à la version téléchargée (dossier des ressources :
`bin/`, `libreoffice/`, `models/`, `tessdata/`), puis dans le dossier de données de l'utilisateur, puis l'installe
à la demande. Tout téléchargement :

- vient d'une adresse figée (version précise) listée dans `checksums.py`, avec son empreinte SHA-256 ;
- est refusé et supprimé si l'empreinte diffère ;
- si l'adresse d'origine a disparu (HTTP 403, 404, 410), est repris depuis la copie de secours du projet (release
  `composants`, remplie par `.github/workflows/mirror.yml` et `packaging/mirror_components.py`), vérifiée par la
  même empreinte. Les fichiers sans licence de redistribution (Kim_Vocal_2) n'y sont jamais recopiés.

LibreOffice tourne avec un profil temporaire durci (`tools/documents/conversion.py`, `harden_profile`) : macros
désactivées et aucune ressource distante chargée (vérifié par `tests/office_links_test.py`).

## Mises à jour

```
GitHub Release vX.Y.Z
├── OpenToolbox-windows.zip              archive complète
├── OpenToolbox-windows-app.zip          application seule (sans bin/, libreoffice/, models/, tessdata/)
├── OpenToolbox-windows-composants.json  inventaire des composants (empreinte de chaque dossier)
├── … idem Linux (.tar.gz) ; macOS : archive complète seulement (application signée d'un bloc)
├── <fichier>.sig2                       signature Ed25519 de chaque fichier (nom, version, empreinte)
├── <fichier>.sig                        ancien format (nom, empreinte), lu par les versions ≤ 1.10.6
└── SHA256SUMS.txt
```

`updater.latest_release()` lit la dernière release. Si l'inventaire signé des composants est identique à celui
de l'installation (`components.json` dans le dossier des ressources), seule l'archive « application » est
téléchargée et les composants existants y sont reliés par liens physiques (`_link_components`). La signature est
vérifiée **avant** le téléchargement : message signé = `"<nom du fichier>\n<version>\n<sha256>\n"` (la version
signée interdit de republier une ancienne archive sous un numéro plus récent), clé publique dans
`updater.PUBLIC_KEY`. Le remplacement se fait au redémarrage par un script (PowerShell ou sh) qui remet
l'ancienne version en place en cas d'échec.

### Clé de signature

- Privée : hors du dépôt, chez le mainteneur, et dans le secret GitHub `OTB_SIGNING_KEY` (PEM Ed25519).
- `packaging/sign_release.sh` (tâche `release`) refuse de signer si la clé ne correspond pas à `PUBLIC_KEY`.
- Changer de clé : générer une paire (`openssl genpkey -algorithm ed25519`), mettre la clé publique brute en
  base64 dans `PUBLIC_KEY`, publier cette version **signée par l'ancienne clé**, puis seulement remplacer le secret.
  Perdre la clé privée oblige les utilisateurs à réinstaller une fois à la main.

## Serveur MCP

`python -m opentoolbox --mcp` (ou `OpenToolbox --mcp`) : JSON-RPC sur l'entrée et la sortie standard, aucun port
ouvert. `exposed_tools()` expose les `BatchTool`, `TransformTool` et `GeneratorTool` (sauf `mcp_exclude`) des
catégories autorisées ; `--compact` n'expose que `find_tools`, `get_tool_schema` et `run_tool`.

Garde-fous (`local_path`) : chemins locaux uniquement (pas d'URL, pas de partage réseau), résolus puis comparés
aux dossiers autorisés. Sans choix explicite, `default_roots()` retient les dossiers de documents et celui des
résultats. Seule la case « Aucune limite » permet d’abandonner cette restriction. Pour un lot, `dated_output_dir()`
calcule la destination par défaut sans écrire sur le disque. `output_dir_path()` contrôle cette destination ou
celle fournie par le client avant que `run_batch()` ne crée le dossier. Les options qui modifient les originaux
requièrent l’autorisation de l’utilisateur. Le serveur ne vérifie pas les mises à jour.

## Construction et CI

`.github/workflows/build.yml` :

| Déclencheur | Tâches |
|---|---|
| Envoi sur `main`, pull request, tag `v*` ou lancement manuel | `tests` sous Python 3.12 sur les trois systèmes, dont `pip check`, Ruff, scripts de tests et catalogues. Linux ajoute le lanceur, mypy et pip-audit. Le job `coverage` mesure la couverture sous Linux. |
| Tag `v*` ou lancement manuel | `build` sur Windows, macOS et Linux avec PyInstaller, composants intégrés, autotest, démarrage réel, test des liens LibreOffice et archives. Linux ajoute le test hors ligne strict. Le job `components` teste l’installation à la demande. |
| Tag `v*` uniquement | `release` attend `build` et `tests`, signe les archives, atteste leur provenance et publie la version. |

Une exécution en échec déclenche `.github/workflows/retry.yml` : les jobs arrêtés par GitHub lui-même (aucune
machine macOS libre, panne réseau pendant un téléchargement) sont relancés 15 minutes plus tard, au plus six fois, et la publication
repart avec eux ; un vrai échec n'est jamais relancé (`packaging/ci_retry.sh`).

Les actions sont épinglées par empreinte de commit. Tests locaux :

```bash
python tests/smoke_test.py          # chaque outil avec ses réglages par défaut ; seuls les refus listés sont admis
python tests/results_test.py        # résultats ouverts et vérifiés : pages, dimensions, durée, contenu
python tests/options_test.py        # chaque valeur de chaque option
python tests/edge_test.py           # fichiers vides, aléatoires, tronqués, noms piégés ; textes hostiles
python tests/text_fuzz_test.py      # outils de texte et générateurs : corpus d'entrées × chaque option (min et max)
python tests/pages_test.py          # pages interactives : chaque champ à ses valeurs extrêmes
python tests/app_test.py            # fenêtre principale : navigation, recherche, palette, favoris, dépôt (préférences isolées)
python tests/install_test.py        # Linux : installer le lanceur, repasser aux sources et retirer le raccourci
python tests/search_test.py         # recherche : classement, fautes de frappe, synonymes, rapidité
python tests/offline_test.py --app <dossier dist> --strict   # réseau coupé : chaque outil hors ligne, aucune connexion
python tests/mcp_test.py            # serveur MCP face à des messages malformés ou hostiles
python tests/regress_test.py        # non-régression : chaque bug corrigé reste corrigé
python tests/updater_test.py        # mise à jour, signature, mise à jour légère, copie de secours (sans réseau)
python tests/calculs_test.py        # calculs français et du quotidien, valeurs calculées à la main
python tests/redact_test.py         # caviardage
python tests/office_links_test.py <soffice ou dossier dist>   # LibreOffice ne suit aucun lien
python packaging/tool_list.py --check
```

## Chaque année

Les barèmes fiscaux et sociaux (`tools/utilitaires/calculs_fr.py`, `calculs_fr_social.py`) portent l'année
`BAREMES_ANNEE` : passé cette année, les outils concernés affichent un avertissement. Mettre à jour les barèmes,
recalculer **à la main** les valeurs de `tests/calculs_test.py`, puis changer `BAREMES_ANNEE`.
