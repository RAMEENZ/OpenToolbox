# Audit technique d’OpenToolbox 1.12.0

Revue du 27 décembre 2026 à partir de `8eac04f`, sur Linux x86_64 et Python 3.12.14.
Le [rapport de la version 1.10.6](../REVIEW.md) reste disponible pour l’historique.

**Décision de publication — attendre la mise à jour de Pillow.** La suite locale passe, mais la commande
de sécurité de la CI signale une vulnérabilité dans le verrou de production. Le contrôle reste bloquant.

## Ce que couvre la revue

- **Structure.** Les 251 identifiants du registre sont uniques. Les huit catégories comptent 137 outils
  par lots, 39 transformations de texte, 27 générateurs et 48 pages personnalisées. MCP en expose 202
  avec les réglages par défaut. L’effacement sécurisé en est exclu. Les quatre outils marqués en ligne
  et les effectifs du [catalogue](OUTILS.md) proviennent du registre.
- **Conventions.** `@register` instancie les outils. Les clés des options `Opt` servent au formulaire,
  aux préférences et au schéma MCP. `modifies_inputs` identifie les options qui touchent aux originaux.
  `run_batch` est commun aux lots de l’interface et de MCP. Les pages sur mesure ont leurs propres
  actions d’enregistrement. La revue s’est concentrée sur ces points communs et sur des outils ciblés.
- **Installation.** Le projet déclare Python ≥ 3.12 et 24 dépendances directes obligatoires. L’installation isolée avec les deux verrous et
  leurs empreintes a réussi. Le contrôle de cohérence porte sur 103 distributions dans cet environnement.
  La roue installée hors du dépôt charge les 251 outils et la traduction anglaise. Les modèles et
  exécutables des archives de bureau relèvent de `packaging/vendor.py`.
- **Dépendances.** Les versions de production, de construction et de HEIC sont regroupées dans
  `requirements.lock`. Les outils de développement ont un verrou distinct. `lxml` et `python-stdnum`
  sont importés directement par le code et installés via `factur-x`. Aucun paquet n’a été ajouté.
- **Secrets.** La recherche ciblée de clés privées PEM, de jetons usuels et de fichiers de secrets
  dans les fichiers suivis n’a révélé aucun secret réel. La clé Ed25519 publiée est publique.
  Le job de publication lit la clé privée dans `secrets.OTB_SIGNING_KEY`. Les valeurs des tests sont
  fictives. Ce contrôle ne couvre ni l’historique Git, ni les secrets configurés sur GitHub.
- **Tests et CI.** Les scripts Qt s’exécutent chacun dans un processus. Pytest répartit aussi les essais
  d’options, les entrées inhabituelles et les tests de texte par outil. La CI teste Python 3.12 sur
  Linux, macOS et Windows. La publication sur tag dépend de `tests` et `build`. Les jobs de couverture
  et d’installation des composants restent indépendants de la publication.

## P0 — Sécurité, pertes de données et blocages

Les chemins partent de la racine du dépôt. Exécuter les commandes avec l’environnement du
[README](../README.md#lancer-depuis-les-sources) activé. Chaque ligne décrit un changement vérifiable séparément.

| État et fichiers | Cause et impact | Correctif minimal | Test et commande |
|---|---|---|---|
| **Ouvert** · `requirements.lock`, `.github/workflows/build.yml` | `pip-audit` signale CVE-2026-137940 sur Pillow 13.0.0. L’étape Linux échoue et empêche la publication. | Dès disponibilité, actualiser uniquement Pillow et ses empreintes, puis contrôler les images et le PDF. | `python -m pip_audit -r requirements.lock --require-hashes --disable-pip` puis `python tests/run_all.py results edge` |
| **Corrigé** · `opentoolbox/mcp_server.py`, `opentoolbox/mcp_dialog.py`, `opentoolbox/core/base.py`, `opentoolbox/core/__init__.py` | La destination datée était créée sans vérifier les dossiers autorisés. Un chemin relatif saisi dans le dialogue pouvait disparaître de la liste et rétablir les dossiers usuels. | Calculer le chemin sans le créer, vérifier les destinations explicites et implicites, refuser une liste invalide et charger la préférence dans l’aperçu en ligne de commande. | Destination hors liste sans création, destination permise, préférences intactes et liste vide en mode restreint. `python tests/run_all.py mcp app regress` |
| **Corrigé** · `opentoolbox/mcp_server.py` | Un tableau non vide pouvait activer une option booléenne. Les entiers étaient tronqués, certains arguments vides ignorés et des traces Python envoyées dans la réponse. | Accepter les valeurs booléennes explicites, refuser les fractions et les types invalides, limiter le détail des erreurs internes renvoyé au client. | Valeurs ambiguës, mode compact, mauvais type de mot de passe, erreur simulée. `python tests/mcp_test.py` |
| **Corrigé** · `opentoolbox/core/model.py`, `opentoolbox/core/widgets.py`, `opentoolbox/tools/workflow.py`, `opentoolbox/app.py` | Un lot combiné vide accédait à `paths[0]`. Un dossier de sortie occupé ou inaccessible pouvait interrompre le lancement. Des préférences étaient écrites avant validation. | Vérifier le nombre d’entrées, créer le dossier dans le travail en arrière-plan, convertir les erreurs de préparation en `ToolError` et valider avant sauvegarde. | Lot vide, chemin occupé, permission refusée simulée et préférences inchangées. `python tests/run_all.py regress app mcp` |
| **Corrigé** · `opentoolbox/app.py`, `opentoolbox/update_dialog.py`, `opentoolbox/core/widgets.py` | Après cinq secondes, les dialogues pouvaient être détruits avec un thread encore actif. [Qt documente le risque de plantage](https://doc.qt.io/qt-6/qthread.html#dtor.QThread). | Annuler et différer la fermeture jusqu’au signal `finished`. | Tâche maintenue active puis libérée dans les deux fenêtres. `python tests/app_test.py` |
| **Corrigé** · `opentoolbox/tools/fichiers/essentiels.py`, `opentoolbox/core/base.py` | Les noms temporaires prévisibles pouvaient écraser un fichier lors du renommage ou de son annulation. Un lien cassé semblait libre. | Réserver un répertoire privé par dossier source, réutiliser ces emplacements au retour arrière et compter les liens cassés comme occupés. | Permutation, conflit en deuxième passe, noms préexistants et lien cassé. `python tests/run_all.py regress results` |
| **Corrigé** · `opentoolbox/tools/fichiers/essentiels.py` | Le réassemblage s’arrêtait au premier trou et publiait un fichier tronqué. | Exiger le premier morceau `.001` et au moins deux morceaux, contrôler la numérotation, le type et les tailles avant écriture. | Série incomplète, autre série de même préfixe, mauvais premier morceau et contenu exact. `python tests/regress_test.py` |
| **Corrigé** · `opentoolbox/core/base.py`, `opentoolbox/tools/media/essentiels.py` | Des durées non finies ou incohérentes passaient le contrôle. Une fin égale à zéro sélectionnait le fichier entier. | Vérifier les durées, autoriser les fractions sur les secondes et distinguer un champ vide de zéro. | Virgule française, valeurs non finies, bornes, coupe et GIF. `python tests/run_all.py regress results` |
| **Corrigé sous Linux** · `install_linux.sh`, `packaging/install.sh` | La réinstallation depuis les sources écrivait à travers le lien vers le binaire. Les espaces et le caractère `&` pouvaient casser le raccourci. | Produire le lanceur dans un fichier temporaire, remplacer le lien et protéger les chemins du raccourci. | Installer une archive factice, basculer vers les sources et désinstaller dans un répertoire personnel isolé. `python tests/install_test.py` |
| **À confirmer sous Windows** · `build_windows.ps1` | Certains codes de sortie étaient ignorés après pip et PyInstaller. La construction pouvait continuer sur des fichiers périmés. | Arrêter le script après un échec et corriger le prérequis Python dans l’en-tête. | Dans un clone jetable sous Windows, vérifier le build léger puis simuler un échec de PyInstaller et contrôler l’absence d’archivage. `powershell -File .\build_windows.ps1` |

### Dépendance bloquante

L’[avis de Pillow](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9)
concerne des opérations entières spécifiques d’`ImageMath`. Aucun appel direct à ce module n’a été trouvé
dans `opentoolbox/`, `tests/` ou `packaging/`. Le blocage de la CI est confirmé, la possibilité de provoquer
ce plantage via un outil d’OpenToolbox reste à établir. L’éditeur désigne 13.1.0 comme version corrigée.
Le 27 décembre, l’index interrogé proposait au plus 13.0.0. Le verrou et la politique d’audit restent inchangés.

Après publication d’une version corrigée, contrôler sa disponibilité et régénérer le verrou selon
[CONTRIBUTING.md](../CONTRIBUTING.md). Vérifier que le diff se limite aux changements nécessaires.

```sh
python -m pip index versions Pillow
uv pip compile pyproject.toml --extra build --extra heic --universal --generate-hashes --python-version 3.12 --upgrade-package pillow -o requirements.lock
git diff -- requirements.lock
python -m pip install --require-hashes -r requirements.lock
python -m pip check
python -m pip_audit -r requirements.lock --require-hashes --disable-pip
python tests/run_all.py results edge
```

## P1 — Documentation, installation et expérience utilisateur

| État et fichiers | Cause et impact | Correctif minimal | Test et commande |
|---|---|---|---|
| **Fait** · `README.md`, `README.en.md`, `docs/ARCHITECTURE.md`, `CHANGELOG.md` | Le parcours de démarrage, les résultats et les différences entre archives et sources étaient dispersés. L’exemple Python ne couvrait que les chemins Unix. | Ajouter une navigation, trois exemples, les prérequis, les commandes par système et les liens vers l’architecture. Corriger la description des déclencheurs CI. | Contrôler les effectifs et les résultats des exemples. `python packaging/tool_list.py --check` et `python tests/results_test.py` |
| **Fait** · `opentoolbox/i18n/en.json` | Les nouveaux refus de dossier et de série incomplète ont besoin d’une traduction. | Actualiser le catalogue anglais et conserver les variables des messages. | `python packaging/i18n_catalog.py --check` et `python tests/i18n_test.py` |
| **Fait** · `pyproject.toml`, `.github/workflows/build.yml` | La construction de la roue avertissait que la déclaration de licence était obsolète. La CI installait en mode `--no-deps` sans vérifier la cohérence finale. | Déclarer MIT au [format SPDX](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/#license), relever le minimum de setuptools à 77.0.3 pour la construction, conserver la version verrouillée 84.2.1 et ajouter `pip check` en CI. | `python -m pip wheel --no-build-isolation --no-deps -w build/wheels .`, installer la roue dans un environnement de test, puis `python -m pip check` et `python -m opentoolbox --selftest autotest.txt` hors du dépôt. |

## P2 — Maintenance et tests complémentaires

| État et fichiers | Problème et action | Test et commande |
|---|---|---|
| **Fait** · `tests/smoke_test.py`, `tests/options_test.py` | Le scénario de comparaison ne fournissait qu’un seul dossier et attendait un refus. Mutualiser la préparation des copies et fournir les deux dossiers. | `python tests/smoke_test.py folder-compare` et `python tests/options_test.py folder-compare` |
| **Fait** · `tests/regress_test.py`, `tests/mcp_test.py`, `tests/app_test.py`, `tests/install_test.py`, `.github/workflows/build.yml` | Les cas P0 ci-dessus, les clés d’options dupliquées et la non-persistance des champs secrets manquaient. Ajouter les cas aux scripts existants et exécuter le nouveau script Linux en CI. | `python tests/run_all.py regress mcp app install` |
| **À faire** · `packaging/tool_list.py`, `README.en.md` | Le contrôle des nombres lit uniquement le README français. Étendre le contrôle aux effectifs anglais et vérifier qu’un nombre volontairement erroné échoue dans une copie de travail. | `python packaging/tool_list.py --check` |
| **Fait** · `tests/results_test.py` | Les contrôles d’exécution ne vérifiaient pas le contenu final d’une chaîne ou la copie des fichiers manquants. Vérifier la taille et le format du résultat, l’absence d’intermédiaires publiés et la conservation des fichiers déjà présents. | `python tests/results_test.py` |
| **Validation préalable requise** · `opentoolbox/tools/fichiers/essentiels.py` | Sans inventaire, une série continue dont la fin manque peut paraître complète. Étudier un manifeste facultatif avec nombre de morceaux et tailles, en conservant la lecture des anciennes séries. | Ajouter des tests de dernier morceau absent et de compatibilité. `python tests/run_all.py regress results` |
| **Validation préalable requise** · `opentoolbox/core/base.py`, `opentoolbox/core/widgets.py`, pages personnalisées | Les pages PDF, images et médias qui appellent directement `make_output_dir` ne partagent pas toutes le traitement des erreurs des lots. Étudier une fonction d’enregistrement commune sur une seule page pilote. | Simuler destination occupée et permission refusée sur la page pilote. `python tests/run_all.py app pages regress` |

## Checklist de validation

- [x] Installation isolée, `python -m pip check`, construction et autotest de la roue hors du dépôt.
- [x] Catalogue des 251 outils et 3 917 textes anglais. Aucun identifiant retiré.
- [x] `python -m ruff check opentoolbox packaging tests`, `python -m mypy` et `git diff --check`.
- [x] `python -m pytest -n 4 -q --cov=opentoolbox` et `python tests/run_all.py` sous Linux. Les 457 cas pytest et les 15 scripts passent, avec 70 % de couverture des lignes mesurées. Ces deux parcours recouvrent en partie les mêmes tests.
- [x] `python tests/office_links_test.py /usr/bin/soffice` avec huit documents, aucune requête observée.
- [x] `python tests/offline_test.py` depuis les sources sous `unshare -rn`. Aucune connexion tentée par les outils,
  sept traitements ignorés faute de modèles d’IA, 45 pages construites et 240 outils ouverts dans la fenêtre.
- [x] `python -m pip_audit -r requirements-dev.lock --require-hashes --disable-pip` sans alerte.
- [ ] Résoudre l’alerte Pillow puis relancer le contrôle du verrou de production.
- [ ] Confirmer les changements sur les machines Windows et macOS de la CI et vérifier les commandes PowerShell.
- [ ] Construire l’archive complète et lancer `python tests/offline_test.py --app dist/OpenToolbox --strict`.
  Les périphériques réels et les interactions manuelles restent à tester séparément.
