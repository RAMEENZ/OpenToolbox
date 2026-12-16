# Revue de code — OpenToolbox 1.10.6 (commit `6f48315`)

Revue en lecture seule du 16 décembre 2026. Elle remplace celle de la 1.10.3 (toujours lisible dans l'historique
git). Chaque remarque cite `fichier:ligne` et a été vérifiée dans le code ; ce qui n'a pas pu être reproduit ou
confirmé est signalé comme tel.

## Suivi des corrections (branche `revue-1.10.6`)

| Réf. | État | Ce qui a été fait |
|---|---|---|
| M1 | ✅ | `app.install_crash_log()` : `sys.excepthook`, `threading.excepthook` et `faulthandler` écrivent dans `data_dir()/logs/erreurs.log` (rotation à 1 Mo) ; une fenêtre par session ; menu Aide › Journal des erreurs ; modèle d'issue mis à jour |
| M2 | ✅ | `BoundedWalk` : 50 000 entrées ou 3 s, puis avis « parcours interrompu » ; miniatures lues par paquets de 12 via `QTimer` après l'affichage de la liste |
| M3 | ✅ | `smoke_test` : liste `EXPECTED_REFUSALS` (outil → raison attendue), tout autre refus échoue ; `tests/results_test.py` : 26 vérifications de résultat (pages, dimensions, durée, chiffrement, renommage croisé, OCR si Tesseract) ; couverture : `pytest --cov` (sous-processus compris) et job `coverage` en CI |
| M4 | ✅ | `media/ia.run_tracked` (Popen + `job.track`) pour `decode_stereo` et `loudness` ; annulation mesurée à 1,0 s ; séparation refusée au-delà de 30 min |
| m1 | ✅ | `<fichier>.sig2` signe `nom\nversion\nempreinte` ; l'application exige `.sig2` (pas de repli sur `.sig`) ; `.sig` reste publié pour les versions ≤ 1.10.6 ; tests : autre version et ancien format refusés |
| m2 | ✅ | `default_roots()` (Documents, Bureau, Téléchargements, Images, Vidéos, Musique, résultats) quand aucun dossier n'est choisi ; case « Aucune limite » explicite |
| m3 | ✅ | extraction dans un dossier de travail puis `os.replace` fichier par fichier ; `_INSTALL_LOCK` dans `ensure()` |
| m4 | ✅ | `7z l -slt` → `seven_zip_size()` → `check_room()` avant l'extraction |
| m5 | ✅ | `run_dialog()` : `exec()` puis `deleteLater()` pour les cinq dialogues |
| m6 | ✅ | `tr("⬆️  Version {version} disponible")`, traduit |
| m7 | ✅ | signal `Prefs.options_reset` ; `OptionsForm.reset_defaults()` sans réenregistrement |
| m8 | ✅ | `get_flattened_data()` aux deux endroits cités, plus `pdf/pages.py:218` trouvé en corrigeant |
| m9 | ✅ | `CHANGELOG.md` + `packaging/release_notes.py` ; la publication prend la section du tag (`body_path`) ; une section manquante arrête la CI avant la compilation |
| s1 | ⛔ écarté | mesuré : le serveur MCP crée de toute façon une `QApplication` (QtWidgets requis) et `core.widgets` ne coûte que 20 ms ; les modules d'outils l'importent aussi : gain nul |
| s2 | ✅ | attribut `Tool.icon` (prioritaire sur `ICONS`), 🗓️ pour `ics-event`, test « chaque outil a son icône » |
| s3 | ✅ | `register()` refuse un identifiant en double ; test d'unicité |
| s4 | ✅ | LibreOffice fourni cherché avant le système ; `shutil.which` avec un PATH sans « . » ni entrée vide |
| s5 | ⚠️ partiel | `environment: release` sur le job de publication ; reste à faire sur GitHub (avec accord) : limiter l'environnement aux tags `v*`, y déplacer `OTB_SIGNING_KEY`, supprimer le secret du dépôt |
| s6 | ✅ | `handle` → `handle` + `dispatch` (22 → 12 et 11) ; `run_batch` → `_process_one` (19 → 16) ; `DownloadPage.run` (24) → `download_links` + `_download_one` |
| s7 | ✅ | mypy étendu à `components.py`, `theme.py`, `tools/workflow.py`, `tools/fichiers/essentiels.py`, `tools/media/ia.py` (33 fichiers, 0 erreur) ; corrigé au passage : deux méthodes `show()` qui masquaient `QWidget.show`, `move()` qui masquait `QWidget.move` |
| s8 | ✅ | la recherche ne fait plus que masquer les grilles Favoris/Récents (`_show_quick`) |
| s9 | ✅ | `.pre-commit-config.yaml`, `CHANGELOG.md`, `CODE_OF_CONDUCT.md`, `pytest-cov` et `pre-commit` dans le verrou de développement |

## Méthode et périmètre

- **Lu en entier, ligne à ligne** : `core/` (base, jobs, model, widgets), `app.py`, `updater.py`, `update_dialog.py`
  (partie tâches), `components.py`, `checksums.py` (structure), `ai_models.py`, `mcp_server.py`, `i18n/`,
  `tools/__init__.py`, `theme.py` (préférences et thème), `tools/fichiers/effacement.py`, la CI
  (`.github/workflows/*.yml`), `packaging/sign_release.sh`, `tests/smoke_test.py`.
- **Lu par zones à risque** : `office_bridge.py`, `conversion.py`, `workflow.py`, extraction d'archives et rangement
  (`fichiers/essentiels.py`), outils système (`maintenance.py`, `utilitaires/essentiels.py`), IA audio
  (`media/ia.py`, `tools/ai.py`), téléchargement vidéo (`media/essentiels.py`).
- **Couvert par analyse automatique sur 100 % des fichiers** (64 modules, 33 600 lignes) : ruff (règles du projet
  et règles élargies), mypy sur tout le paquet, recherche de motifs (subprocess, `shell=True`, eval/pickle/yaml,
  extraction d'archives, accès réseau, encodages, `except` nus), un script AST qui cherche les accès aux widgets
  depuis les fonctions passées à un `Job`, et une vérification des identifiants et icônes des 251 outils.
- **Pas lu ligne à ligne** : le corps des ~200 outils de calcul, d'image, de PDF et de texte. Ils sont exercés par
  la suite de tests (voir plus bas), qui vérifie surtout qu'ils ne plantent pas.

## Architecture en bref

1. Application de bureau PySide6 (Python 3.12) ; point d'entrée `opentoolbox/app.py:main`. `--mcp` lance un
   serveur MCP sur stdio, `--selftest` un autotest de la version compilée.
2. `core/base.py` (chemins, programmes externes, sans widgets), `core/jobs.py` (`Job` = un `QThread` par
   traitement), `core/model.py` (`Opt`, `BatchTool`, `run_batch`), `core/widgets.py` (formulaire, liste de
   fichiers, panneau d'exécution).
3. 251 outils dans `tools/<catégorie>/`, enregistrés par `@register`. Quatre formes : `BatchTool`,
   `TransformTool`, `GeneratorTool` (formulaire, schéma MCP et tests générés depuis les `Opt`) et `Tool` (page libre).
4. Les résultats sont écrits dans un dossier de travail caché, puis publiés sans jamais écraser (`_publish`).
5. Composants (FFmpeg, 7-Zip, LibreOffice, modèles d'IA) téléchargés à la demande, adresse figée et SHA-256 imposé.
6. Mise à jour intégrée signée Ed25519, remplacement au redémarrage par un script PowerShell ou sh.
7. Traduction maison (`tr()`, `N_()`, `i18n/en.json`), complétude vérifiée en CI.
8. CI GitHub Actions : tests sur Linux, Windows et macOS ; construction PyInstaller, signature, attestation et
   publication sur tag `v*`.

## Outils d'analyse lancés

| Outil | Résultat |
|---|---|
| `ruff check opentoolbox packaging tests` (règles du projet) | ✅ aucune erreur |
| `ruff --select C901` (complexité > 10) | 72 fonctions ; les pires : `media/essentiels.py:852 run` (24), `systeme/essentiels.py:490 battery_info` (22), `fichiers/dossiers.py:297 identify` (22), `mcp_server.py:538 handle` (22), `core/model.py:102 run_batch` (19) |
| ruff règles élargies (E, PL, RUF, SIM, TRY, PTH, UP…) | surtout du style : 596 lignes trop longues, 489 imports locaux (voulus : démarrage rapide), 189 RUF012 ; à noter : 22 `subprocess.run` sans `check` (codes de retour lus à la main, vérifié) et 3 PLE2502 (`texte/essentiels.py:405-407`, caractères bidirectionnels volontaires dans un outil de nettoyage de texte) |
| `mypy` (périmètre CI : 28 fichiers) | ✅ aucune erreur |
| `mypy opentoolbox` (64 fichiers) | 332 erreurs dans 28 fichiers (82 `union-attr`, 53 `arg-type`…) ; celles examinées (`texte/essentiels.py:713`, `:979`) sont des faux positifs de rétrécissement de type, aucune n'a révélé de bug |
| `pytest -n auto` | ✅ **454 réussis** en 2 min 13 ; 6 avertissements `Image.getdata` (voir 🟡) |
| `pip-audit` (`requirements.lock`, `requirements-dev.lock`) | ✅ aucune faille connue |
| `bandit` | **non installé** (pas installé, comme demandé) ; la règle `S` de ruff, équivalente, passe |
| `coverage` | **non installé** : la couverture réelle n'a pas pu être mesurée |

---

## 1. Synthèse

**Note globale : 8/10.**

Un projet nettement au-dessus de la moyenne des applications de bureau Python : la sécurité a été pensée
(téléchargements, MCP, mises à jour), les fichiers de l'utilisateur sont protégés par construction, et la CI est
rigoureuse. Ce qui manque surtout : la capacité à diagnostiquer une erreur chez un utilisateur, des tests qui
vérifient les résultats (pas seulement l'absence de plantage), et quelques traitements encore faits dans le fil de
l'interface. **Aucun problème critique n'a été trouvé.**

**Forces**
1. **Chaîne d'approvisionnement** : chaque téléchargement a une adresse figée et une empreinte SHA-256
   (`components.py:84-88`), avec une copie de secours vérifiée par la même empreinte. Les actions de la CI sont
   épinglées par empreinte de commit, les dépendances installées avec `--require-hashes`, et chaque version est
   signée et attestée.
2. **Fichiers de l'utilisateur** : écriture dans un dossier de travail puis publication sans écraser
   (`core/model.py:331-360`), nettoyage en cas d'échec ou d'annulation, `ffmpeg_safe` qui limite FFmpeg aux
   fichiers locaux (`core/base.py:337-358`), extraction d'archives avec `filter="data"` et contrôle de place.
3. **Serveur MCP défensif** : réseau coupé au niveau des sockets (`mcp_server.py:749-769`), chemins UNC et adresses
   web refusés (`:156-175`), dossiers de démarrage interdits en écriture (`:201-233`), options destructives masquées
   par défaut, outils irréversibles exclus (`mcp_exclude`).

**Risques majeurs**
1. **Erreurs invisibles dans la version compilée** : aucun `sys.excepthook` ni journal, et pas de console
   (`console=False`). Une exception dans un slot Qt disparaît sans laisser de trace.
2. **Tests de non-plantage plutôt que de justesse** : un outil qui renverrait un résultat faux, ou qui refuserait
   tous ses fichiers, passerait toute la suite.
3. **Fil de l'interface bloqué** au dépôt d'un gros dossier (parcours récursif et miniatures faits dans le fil de
   l'interface), et deux traitements FFmpeg qu'« Annuler » n'arrête pas.

---

## 2. Problèmes classés par gravité

### 🔴 Critique

Aucun problème critique vérifié.

### 🟠 Majeur

#### M1. Exceptions non gérées perdues dans la version compilée
`opentoolbox.spec:45`, `opentoolbox/app.py:826`, `opentoolbox/app.py:1268-1310`

```python
# opentoolbox.spec:45
    console=False,
# app.py:826 — seul appel, vers le crochet par défaut
                    sys.excepthook(type(e), e, e.__traceback__)  # journalisé (et détecté par les tests)
```

Aucun `sys.excepthook`, aucun `logging` ni `faulthandler` dans `opentoolbox/` (vérifié : seuls les tests en
installent). Avec `console=False`, PyInstaller laisse `sys.stderr` à `None` : une exception levée dans un slot
(clic, minuteur, signal de fin de tâche) est écrite… nulle part. L'utilisateur voit un bouton sans effet, et le
rapport de bug ne contient rien. Le commentaire « journalisé » de la ligne 826 n'est vrai qu'en développement.

**Correctif proposé** (dans `main()`, avant `MainWindow()`) :

```python
# après
def install_crash_log() -> None:
    import faulthandler, traceback
    log = data_dir() / "logs" / "erreurs.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    f = open(log, "a", encoding="utf-8", buffering=1)  # gardé ouvert : faulthandler en a besoin
    faulthandler.enable(f)  # plantages natifs (Qt, onnxruntime)

    def hook(t, e, tb):
        f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} {APP_VERSION}\n{''.join(traceback.format_exception(t, e, tb))}")
        QMessageBox.warning(None, APP_NAME, tr("Erreur inattendue, détails dans {log}", log=log))
    sys.excepthook = hook
```

Ajouter ensuite « Aide › Ouvrir le journal des erreurs » et le citer dans le modèle d'issue `bug.md`.

#### M2. Dossier déposé parcouru dans le fil de l'interface
`opentoolbox/core/widgets.py:499-503` et `:468-477`

```python
            elif p.is_dir():
                found = (x for x in p.rglob("*") if x.is_file() and self.accepts(x))
                cands = sorted(itertools.islice(found, MAX_DIR_FILES + 1))
```

`_add_paths` est appelé par le glisser-déposer et par la boîte de dialogue, donc dans le fil de l'interface.
`MAX_DIR_FILES` arrête la liste à 5 000 fichiers **acceptés**, pas le parcours : déposer `C:\` sur un outil qui
n'accepte que `.heic` parcourt tout le disque avant de rendre la main (plusieurs minutes, fenêtre figée, Windows
propose de la fermer). Ensuite, `_icon` lit une miniature (`QImageReader`) par image, toujours dans ce fil : jusqu'à
5 000 lectures de fichiers de 40 Mo au plus. Non chronométré ici, mais le chemin de code est certain.

**Correctif proposé** : borner aussi le nombre d'entrées parcourues et le temps, et charger les miniatures plus tard.

```python
# avant
found = (x for x in p.rglob("*") if x.is_file() and self.accepts(x))
# après : au plus 50 000 entrées visitées ou 3 s, puis message « parcours interrompu »
deadline = time.monotonic() + 3
seen = itertools.islice(p.rglob("*"), 50_000)
found = (x for x in seen if time.monotonic() < deadline and x.is_file() and self.accepts(x))
```

Pour les miniatures : icône générique tout de suite, puis `QTimer.singleShot(0, …)` par lots de 50, ou un
`QThreadPool` qui renvoie des `QImage` (pas des `QPixmap`, réservés au fil de l'interface).

#### M3. Les tests vérifient l'absence de plantage, rarement la justesse
`tests/smoke_test.py:137-138` (même logique dans `options_test.py` et `edge_test.py`)

```python
        except ToolError:
            counts["refus"] += 1
```

Un refus explicite (`ToolError`) compte comme un succès, et un résultat n'est jamais comparé à une valeur attendue.
Lors de cette revue : 163 réussis, **22 refus** et 18 ignorés dans `smoke_test`, avec les réglages par défaut. Un
outil qui se mettrait à refuser tous ses fichiers, ou qui produirait un PDF vide, passerait toute la CI. Seuls
`calculs_test.py`, `regress_test.py` (58 vérifications) et `redact_test.py` contrôlent des valeurs. `coverage`
n'est pas installé, donc la couverture réelle est inconnue.

**Correctif proposé** :
1. Dans `smoke_test`, une liste blanche des refus attendus (`EXPECTED_REFUSALS = {"pdf-unlock": "mot de passe", …}`) :
   tout autre refus fait échouer le test.
2. Une vingtaine de tests de résultat sur les outils les plus utilisés : fusion de PDF (nombre de pages),
   compression d'image (taille inférieure, dimensions gardées), conversion vidéo (durée lue par ffprobe), OCR (mot
   attendu), renommage (noms obtenus).
3. `pytest --cov=opentoolbox` en CI, sans seuil au début, pour voir les zones jamais exécutées.

#### M4. FFmpeg lancé hors `Job` : « Annuler » sans effet, sans délai maximal
`opentoolbox/tools/media/ia.py:36` et `:304`

```python
        p = subprocess.run(ffmpeg_safe([exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vn",
                                        "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"]), stdout=subprocess.PIPE, stderr=err,
                           stdin=subprocess.DEVNULL, **_popen_kwargs())
```

`decode_stereo` (séparation voix et musique) et `loudness` (podcast) lancent FFmpeg directement : `job.cancel()`
ne le connaît pas (contrairement à `pcm_chunks`, `tools/ai.py:65`, qui utilise `job.track`). Sur un fichier d'une
heure, « Annuler » attend la fin du décodage. De plus, `decode_stereo` charge tout l'audio en mémoire
(float32, stéréo, 44,1 kHz : environ 1,3 Go par heure) avant de vérifier quoi que ce soit.

**Correctif proposé** :

```python
# après : même mécanisme que pcm_chunks
with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, stdin=subprocess.DEVNULL, **_popen_kwargs()) as proc, \
        job.track(proc):
    data = proc.stdout.read()
    code = proc.wait()
job.check()
```

Et refuser au-delà d'une durée maximale (lue par `probe`) avant de décoder, avec un message clair.

### 🟡 Mineur

#### m1. La signature d'une mise à jour ne couvre pas son numéro de version
`opentoolbox/updater.py:101-103`, `packaging/sign_release.sh:22`

```python
def signed_message(name: str, sha256: str) -> bytes:
    return f"{name}\n{sha256.lower()}\n".encode()
```

Le nom des fichiers ne change pas d'une version à l'autre (`OpenToolbox-windows.zip`), et la version vient de
`tag_name`, non signé. Quelqu'un qui peut publier une release (mais n'a pas la clé) peut republier une **ancienne**
archive signée sous le tag `v99.0.0` : elle passe toutes les vérifications et remplace une version plus récente
(retour arrière vers une version vulnérable). Portée limitée, car la clé est elle-même un secret du dépôt (voir s5).

**Correctif proposé** : signer `f"{name}\n{version}\n{sha256}\n"`. Pour la transition, publier les deux signatures
(`.sig` à l'ancien format pour les versions déjà installées, `.sig2` au nouveau) pendant quelques versions.

#### m2. Aucune limite de dossiers par défaut pour le serveur MCP
`opentoolbox/mcp_server.py:178-182`

```python
def within_allowed(p: Path) -> bool:
    if not ALLOWED_ROOTS:
        return True
```

Sans réglage, un assistant peut faire lire n'importe quel fichier lisible par l'utilisateur (`~/.ssh`, profils de
navigateur) par un outil, et en écrire une copie convertie dans un dossier de résultats. Le risque concret est
l'injection de consignes : un document piégé qui demande à l'assistant de « convertir ~/.ssh/id_ed25519 en PDF ».
Le réglage existe (Aide › Connecter à une IA), mais il est facultatif.

**Correctif proposé** : par défaut, Documents, Bureau, Téléchargements, Images, Vidéos et Musique, plus le dossier
des résultats. Une case « aucune limite » explicite pour qui le souhaite.

#### m3. Installation de FFmpeg non atomique
`opentoolbox/components.py:177` et `:189`

```python
                        with z.open(n) as src, open(bin_ / parts[-1], "wb") as dst:
```

Les exécutables sont écrits directement dans `bin/`. Une coupure pendant l'extraction, ou deux outils qui
installent FFmpeg en même temps (deux pages lancées coup sur coup), laissent un `ffmpeg.exe` tronqué.
`find_exe` le trouve ensuite et ne le réinstalle plus : l'outil échoue jusqu'à une suppression manuelle.
(`ai_models.Model.installer` fait déjà les choses correctement : dossier temporaire puis `rename`.)

**Correctif proposé** : extraire dans `tempfile.mkdtemp(dir=bin_.parent)`, puis `os.replace` fichier par fichier ;
protéger `ensure()` par un `threading.Lock` par composant.

#### m4. Extraction 7z et RAR sans contrôle de place
`opentoolbox/tools/fichiers/essentiels.py:574-582`

```python
            exe = find_7z(job)
            ...
                job.exec_cmd([exe, "x", "-y", f"-o{dest}", str(path)], stdin_text=o["pw"] + "\n")
```

ZIP, TAR et fichiers compressés seuls passent par `check_room` ou un comptage pendant la copie ; pas les 7z et
RAR. Une archive piégée (quelques Ko qui se décompressent en plusieurs To) remplit le disque.

**Correctif proposé** : `7z l -slt` d'abord, somme des `Size =`, puis `check_room(total, out)`.

#### m5. Dialogues jamais détruits
`opentoolbox/app.py:886`, `:965`, `:970`, `:986`, `:1006`

```python
    def show_deps(self):
        ComponentsDialog(self).exec()
```

Chaque ouverture crée un dialogue dont le parent est la fenêtre principale, et il n'est jamais supprimé (pas de
`deleteLater`, pas de `WA_DeleteOnClose`). Le dialogue des composants contient un `RunPanel` et plus de 30 lignes de
widgets ; celui des fichiers déposés, une carte par outil compatible. La mémoire croît à chaque ouverture, pendant
toute la session (qui peut durer des jours avec la zone de notification).

**Correctif proposé** :

```python
# après
    def show_deps(self):
        dlg = ComponentsDialog(self)
        dlg.exec()
        dlg.deleteLater()
```

#### m6. Bouton de mise à jour non traduit
`opentoolbox/app.py:954`

```python
        self._checker.found.connect(lambda rel: self.show_update_button(f"⬆️  Version {rel.version} disponible", rel))
```

Le texte échappe à `tr()` : en anglais, le bouton s'affiche en français. La ligne 951, juste au-dessus, est bien
traduite. **Correctif** : `tr("⬆️  Version {version} disponible", version=rel.version)`, puis
`i18n_catalog.py --update`.

#### m7. « Effacer les réglages mémorisés » est annulé par les pages déjà ouvertes
`opentoolbox/app.py:553-559`, `opentoolbox/core/widgets.py:141-166`

```python
    def reset_options(self):
        s = QSettings()
        s.beginGroup("options")
        s.remove("")
```

Les formulaires déjà affichés gardent leurs valeurs, et le moindre changement les réenregistre (`_save` écrit
toutes les options de l'outil). Le message « ils reprendront leurs valeurs par défaut au prochain démarrage » est
donc faux pour tout outil ouvert depuis le lancement.

**Correctif proposé** : remettre aussi les valeurs par défaut dans les `OptionsForm` existants (signal
`prefs().options_reset`), ou détruire les pages en cache (`self.pages`).

#### m8. API Pillow retirée en octobre 2027
`opentoolbox/tools/images/effets.py:273` et `:446`

```python
            gd, idt = list(g.getdata()), list(inv.getdata())
```

`Image.getdata` est obsolète et disparaît dans Pillow 14 (avertissement levé par pytest). Le jour où le verrou
passera à Pillow 14, `img-filters` et `img-compare` casseront. **Correctif** : `get_flattened_data()`, ou numpy
(`np.asarray(img)`), déjà une dépendance.

#### m9. Notes de version incomplètes, alors que l'application les affiche
`.github/workflows/build.yml:191`

```yaml
          generate_release_notes: true
```

Les notes sont générées à partir des pull requests seulement. Or la plupart des changements arrivent par des
commits directs sur `main` : les notes de la 1.10.5 ne contiennent que le lien « Full Changelog » (vérifié), alors
que cette version change le comportement de la conversion Word. `UpdateDialog` montre ces notes aux utilisateurs.

**Correctif proposé** : un `CHANGELOG.md` tenu à la main (section par version), dont la section du tag sert de
`body` à la release.

### 🔵 Suggestions

#### s1. `core` importe toujours les widgets Qt
`opentoolbox/core/__init__.py:433-454`

`core/model.py` se veut « sans interface », mais `from ..core import ToolError` charge `core/widgets.py`, donc
QtWidgets. Conséquences : les fonctions pures ne se testent pas sans Qt, le serveur MCP charge des widgets inutiles,
et `core/__init__` réexporte des noms privés (`_CURRENT`, `_popen_kwargs`). Suggestion : importer les widgets à la
demande (`__getattr__` de module, PEP 562) et faire passer les nouveaux modules par `core.base` et `core.model`.

#### s2. Ajouter un outil oblige à modifier deux listes centrales
`opentoolbox/tools/__init__.py:20-94` (icônes) et `:114-138` (imports)

L'icône vit dans un dictionnaire central plutôt que sur la classe, et un nouveau module doit être ajouté à la main
dans `load_all`. Constat de cette revue : `ics-event`, ajouté hier, n'a pas d'icône propre (seul outil dans ce
cas) et prend celle de sa catégorie. Suggestion : un attribut `icon = "📅"` sur `Tool` (le dictionnaire restant le
repli), et un test qui exige une icône pour chaque outil.

#### s3. Aucun contrôle d'unicité des identifiants d'outils
`opentoolbox/tools/__init__.py:103-105`

```python
def register(cls):
    REGISTRY.append(cls())
    return cls
```

Deux outils avec le même `id` se partageraient favoris, réglages mémorisés et nom MCP (le second masquerait le
premier). Aujourd'hui aucun doublon (vérifié). **Correctif** :
`assert all(t.id != cls.id for t in REGISTRY), f"id en double : {cls.id}"`.

#### s4. `shutil.which` cherche aussi dans le dossier courant sous Windows
`opentoolbox/core/base.py:242`

Sous Windows, `shutil.which` consulte le dossier courant (sauf si la variable `NoDefaultCurrentDirectoryInExePath`
est définie), et `soffice` est cherché ainsi **avant** le LibreOffice intégré (`:245-249`). Je n'ai pas vérifié quel
est le dossier courant quand l'application est lancée par « Ouvrir avec » : si c'est le dossier du document, un
`soffice.exe` posé à côté serait exécuté. Suggestion : chercher d'abord les composants intégrés, et appeler
`shutil.which` avec un `path` qui exclut `"."`.

#### s5. Protéger la clé de signature par un environnement GitHub
`.github/workflows/build.yml:169-185`

Le secret `OTB_SIGNING_KEY` est accessible à tout workflow du dépôt. Un environnement `release` avec relecteur
obligatoire et restriction aux tags `v*` réduirait l'exposition, si un compte ou un jeton ayant les droits
d'écriture était compromis.

#### s6. Fonctions trop longues
72 fonctions dépassent une complexité de 10 (voir le tableau des outils). Les plus risquées à modifier :
`mcp_server.py:538 handle` (22, protocole), `core/model.py:102 run_batch` (19, cœur des traitements),
`media/essentiels.py:852 run` (24, imbrique `work`, deux crochets et la gestion d'erreurs). Les découper en
fonctions nommées les rendrait testables une à une.

#### s7. Typage progressif à étendre
mypy est bloquant sur 28 fichiers sur 64. Prochains candidats, car critiques et peu bruyants : `components.py`,
`theme.py`, `tools/workflow.py`, `tools/fichiers/essentiels.py`.

#### s8. Recherche de l'accueil
`opentoolbox/app.py:437-446`

Chaque frappe dans la recherche appelle `rebuild_quick`, qui détruit et recrée les grilles « Favoris » et
« Récents », alors qu'elles sont masquées pendant une recherche. Il suffit de changer leur visibilité.

#### s9. Expérience contributeur
Points forts : `CONTRIBUTING.md` complet (français et anglais), modèles d'issue et de pull request, `run_all.py`,
mode d'emploi « Ajouter un outil » clair. Manquent : un `.pre-commit-config.yaml` (ruff, `tool_list.py --check`,
`i18n_catalog.py --check`, qui font échouer la CI aujourd'hui), un `CHANGELOG.md` (voir m9) et un
`CODE_OF_CONDUCT.md`.

### Dépendances et licences
67 paquets verrouillés avec empreintes, aucune faille connue. Licences compatibles avec une distribution sous MIT :
PySide6 en LGPL-3.0 (bibliothèques séparées dans le dossier PyInstaller : remplaçables, l'obligation est respectée),
python-stdnum en LGPL, certifi et tqdm en MPL-2.0, le reste en MIT, BSD ou Apache. FFmpeg (version GPL) et 7-Zip
sont des programmes séparés, lancés comme processus : simple agrégation, les licences sont fournies dans
`packaging/licenses/`. `mdx-vocals` (Kim_Vocal_2, sans licence) est volontairement non redistribué et seulement
téléchargé à la demande (`ai_models.py:34`) ; c'est le bon choix, à garder. Le verrou contient des bibliothèques
réseau inutilisées (`huggingface-hub`, `httpx2`, `fsspec`), tirées par d'autres paquets ; l'autotest vérifie qu'elles
ne sont pas embarquées (`app.py:1244-1249`).

### Hors ligne
Aucun appel réseau caché. Les seuls accès sont déclenchés par l'utilisateur : composants et modèles (empreinte
imposée), vérification des mises à jour (après consentement explicite, `update_dialog.py:185-204`), téléchargement
vidéo, test de débit, outils réseau. Pas de télémétrie. En mode MCP, tout accès réseau est bloqué.

---

## 3. Plan d'action (rapport impact / effort décroissant)

| # | Action | Réf. | Effort |
|---|---|---|---|
| 1 | Journal des erreurs : `sys.excepthook` + `faulthandler` vers `data_dir()/logs`, menu « Ouvrir le journal » | M1 | S |
| 2 | Traduire le bouton de mise à jour | m6 | S |
| 3 | Détruire les dialogues après `exec()` | m5 | S |
| 4 | Remplacer `getdata()` avant Pillow 14 | m8 | S |
| 5 | Liste blanche des refus attendus dans `smoke_test` (un refus inattendu fait échouer) | M3 | S |
| 6 | Cadrer FFmpeg dans `job.track` pour la séparation de voix et le podcast, plus une durée maximale | M4 | S |
| 7 | Borner le parcours d'un dossier déposé et charger les miniatures en différé | M2 | M |
| 8 | Installation de FFmpeg atomique et verrouillée | m3 | M |
| 9 | Dossiers MCP autorisés par défaut (documents usuels) | m2 | M |
| 10 | Une vingtaine de tests de résultat et la couverture en CI | M3 | L |

Ensuite : contrôle de place pour 7z et RAR (m4, S), signature qui couvre la version (m1, M), `CHANGELOG.md` (m9, S),
environnement GitHub pour la clé (s5, S).

## 4. Quick wins (moins de 15 minutes chacun)

- `app.py:954` : entourer le texte de `tr()` et lancer `i18n_catalog.py --update` (m6).
- `dlg.deleteLater()` après chaque `exec()` dans `app.py` (m5).
- `effets.py:273` et `:446` : `getdata()` → `get_flattened_data()` (m8).
- Contrôle d'unicité dans `register` (s3).
- Icône de `ics-event` dans `ICONS` (s2).
- `.pre-commit-config.yaml` avec ruff et les deux `--check` (s9).
- Ajouter `coverage` à `requirements-dev.in` et `--cov` à la commande pytest (M3, première étape).
