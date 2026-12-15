# Revue de code — OpenToolbox 1.10.3 (commit `a7cb3c3`)

Revue en lecture seule, le 15 décembre 2026. Chaque remarque cite `fichier:ligne` ; ce qui n'a pas été reproduit est
signalé comme tel.

## Architecture en bref

- Application de bureau PySide6, ~30 100 lignes de Python (`opentoolbox/`), ~2 900 lignes de tests et d'outillage.
- Point d'entrée `opentoolbox/app.py:main` ; `--mcp` lance un serveur MCP (stdio), `--selftest` un autotest.
- `core/` : `base.py` (chemins, programmes externes), `jobs.py` (`Job`, un `QThread` par traitement), `model.py`
  (`Opt`, `Tool`, `BatchTool`, `run_batch` qui écrit dans un dossier de travail puis publie sans écraser), `widgets.py`.
- 250 outils sous `tools/<catégorie>/`, enregistrés par `@register` ; quatre formes : `BatchTool`, `TransformTool`,
  `GeneratorTool` (exposées automatiquement au MCP et aux tests) et `Tool` (page Qt libre).
- `components.py` + `checksums.py` : FFmpeg, 7-Zip, LibreOffice, modèles d'IA téléchargés à la demande, SHA-256 imposé.
- `updater.py` : mise à jour intégrée signée Ed25519, remplacement au redémarrage par script PowerShell ou sh.
- i18n maison (`tr()`, `en.json` vérifié en CI). Tests = scripts autonomes (pas pytest), lancés par `tests/run_all.py`.
- CI GitHub Actions : tests sur Linux, Windows et macOS ; build PyInstaller, signature et release sur tag `v*`.

## Outils d'analyse lancés

| Outil | Résultat |
|---|---|
| `ruff check` (config du projet : F, E9, B, S, BLE) | ✅ aucune erreur |
| `ruff --select C901` (complexité > 15) | 21 fonctions, dont `media/essentiels.py:801 run` (26), `mcp_server.py:538 handle` (22), `core/model.py:101 run_batch` (19) |
| `ruff` règles élargies (E, PL, RUF, SIM, TRY…) | surtout du style : 595 E501, 482 imports locaux (voulus : démarrage rapide), 188 RUF012 (listes mutables de classe, jamais modifiées : vérifié) |
| `mypy` (périmètre CI : 9 fichiers) | ✅ aucune erreur |
| `mypy` sur tout le paquet (64 fichiers) | 350 erreurs dans 36 fichiers ; celles examinées à la main sont des faux positifs de typage (Optional, Qt) — aucune n'a révélé de bug |
| `pytest` | **non installé** (et les tests ne sont pas écrits pour pytest) |
| `bandit` | **non installé** ; la règle `S` de ruff (équivalent de bandit) passe |
| `pip-audit` | **non installé** : aucune vérification des CVE des dépendances n'a pu être faite |

---

## 1. Synthèse

**Note globale : 7,5 / 10.** Projet nettement au-dessus de la moyenne en sécurité et en tests pour un projet porté
par une seule personne. Les faiblesses sont surtout des gels de l'interface, une CI fragile au réseau et une base de
code difficile d'accès pour un contributeur non francophone.

**3 forces**

1. **Sécurité pensée de bout en bout** : mises à jour signées Ed25519 vérifiées *avant* téléchargement
   (`updater.py:246`), aucun téléchargement sans SHA-256 connu (`components.py:84-88`), FFmpeg confiné aux fichiers
   locaux (`core/base.py:331`), CSV protégés contre l'injection de formules (`core/base.py:362`), serveur MCP
   cloisonné (chemins UNC refusés `mcp_server.py:162`, dossiers de démarrage interdits `mcp_server.py:201`, sockets
   coupés `mcp_server.py:749`). Ni `shell=True`, ni `eval`, ni `pickle`, ni `except:` nu dans tout le paquet.
2. **Traitements sans casse** : `run_batch` écrit dans un dossier de travail caché puis publie sans jamais écraser
   (`core/model.py:180-227`) ; l'annulation tue aussi le programme externe (`core/jobs.py:55-62`) ; la fermeture
   attend la fin des tâches au lieu de détruire un `QThread` actif (`app.py:1092-1106`).
3. **Tests et CI exigeants** : fuzz de chaque outil texte, chaque valeur de chaque option, fichiers piégés, serveur
   MCP malmené ; dépendances verrouillées par empreinte (`--require-hashes`), actions épinglées par commit, catalogue
   de traduction et liste des outils vérifiés. Discipline d'encodage remarquable : un seul `read_text()` sans
   `encoding=` dans tout le paquet (vérifié par analyse de l'AST).

**3 risques majeurs**

1. **Expressions régulières de l'utilisateur sans limite de temps**, exécutées dans le thread de l'interface : un
   motif comme `(a+)+$` gèle l'application sans recours (mesuré : ×4 toutes les 2 lettres).
2. **Gels de l'interface et tâches impossibles à arrêter** : dossier déposé parcouru en entier dans le thread de
   l'interface ; `ffprobe` lancé sans délai maximal ni annulation possible.
3. **CI dépendante d'Internet et des machines macOS de GitHub** : la version 1.10.3 a été bloquée deux fois ce jour
   (DNS en échec pendant le téléchargement de FFmpeg, puis aucune machine macOS disponible).

---

## 2. Problèmes classés par gravité

Aucun problème **🔴 critique** n'a été trouvé : rien ne permet, d'après le code lu, d'exécuter du code, de sortir du
dossier de résultats ou de contourner la signature des mises à jour.

### 🟠 Majeur

#### M1. Expressions régulières de l'utilisateur sans délai maximal (gel de l'interface, tâche bloquée)

- `opentoolbox/tools/texte/developpement.py:97` et `:107` (testeur de regex, page Qt)
- `opentoolbox/tools/texte/outils.py:616` (`find-replace`, `TransformTool`)
- `opentoolbox/tools/texte/essentiels.py:132-135` (`TransformPage.update_output`, thread de l'interface)
- `opentoolbox/tools/fichiers/dossiers.py:573` (`replace-in-files`) et `opentoolbox/tools/pdf/contenu.py:93` (`pdf-redact`)

```python
# texte/developpement.py:97, 107 — exécuté 200 ms après chaque frappe, dans le thread de l'interface
rx = re.compile(pat, flags)
...
matches = list(itertools.islice(rx.finditer(text), 2000))
```

**Risque.** Le moteur `re` revient en arrière de façon exponentielle sur certains motifs. Mesure faite dans le venv
du projet avec `re.search(r'(a+)+$', 'a' * n + 'b')` : 0,09 s (n = 20), 0,35 s (22), 1,38 s (24), donc environ 90 s
pour 30 lettres et des jours pour 40. Dans le testeur ou dans « Rechercher et remplacer », l'application se fige
pendant la frappe et doit être tuée. Dans un `BatchTool` (caviardage, remplacement dans des fichiers) ou via le serveur
MCP, la tâche ne peut pas être annulée (`job.check()` n'est jamais rappelé pendant `re`) ; elle occupe alors un des
`SLOTS` MCP (`mcp_server.py:34`) jusqu'à la fin du processus, et empêche la fermeture de l'application (voir M3).

**Correctif proposé.** Le module tiers `regex` accepte un délai maximal (paramètre `timeout` des méthodes de
recherche ; non installé dans ce venv, donc à vérifier sur la version choisie, tout comme sa licence). Sans nouvelle
dépendance, on peut au minimum sortir l'aperçu en direct du thread de l'interface et borner la taille du texte.

```python
# avant
rx = re.compile(pat, flags)
matches = list(itertools.islice(rx.finditer(text), 2000))

# après (module « regex », compatible avec la syntaxe de re)
import regex
rx = regex.compile(pat, flags)
try:
    matches = list(itertools.islice(rx.finditer(text, timeout=0.5), 2000))
except TimeoutError:
    self.status.setText(tr("⚠ Expression trop coûteuse (retour arrière exponentiel) : simplifiez-la."))
    return
```

#### M2. Dossier déposé parcouru en entier dans le thread de l'interface

- `opentoolbox/core/widgets.py:491-494`
- à comparer avec `opentoolbox/app.py:215-216`, qui se protège explicitement du même cas

```python
# core/widgets.py:493-494 — aucun plafond, thread de l'interface
elif p.is_dir():
    cands = sorted(x for x in p.rglob("*") if x.is_file() and self.accepts(x))

# app.py:215-216 — le cas est connu et borné ici seulement
for p in paths:  # 500 fichiers suffisent pour juger (déposer C:\ ne doit pas tout parcourir)
    files += list(itertools.islice((x for x in p.rglob("*") if x.is_file()), 500)) if p.is_dir() else [p]
```

**Risque.** Déposer son dossier personnel ou `C:\` sur un outil (ou passer par `MainWindow.suggest`,
`app.py:889`) parcourt tout le disque dans le thread de l'interface : gel de plusieurs minutes, puis des centaines de
milliers de `QListWidgetItem` avec une icône chacun (`widgets.py:514-521`). Sur un lecteur réseau, chaque `stat()` peut
bloquer longtemps. Gravité tirée du code ; non reproduit.

**Correctif proposé** (rapide : plafond et message, comme dans `app.py`) :

```python
# avant
elif p.is_dir():
    cands = sorted(x for x in p.rglob("*") if x.is_file() and self.accepts(x))

# après
MAX_FILES = 5000
elif p.is_dir():
    it = (x for x in p.rglob("*") if x.is_file() and self.accepts(x))
    cands = sorted(itertools.islice(it, MAX_FILES + 1))
    if len(cands) > MAX_FILES:
        cands = cands[:MAX_FILES]
        self.count_label.setText(tr("Plus de {n} fichiers : seuls les {n} premiers sont ajoutés.", n=MAX_FILES))
```

À terme, faire le parcours dans un `Job`, comme les autres traitements.

#### M3. `ffprobe` sans délai maximal ni annulation, et fermeture qui attend sans limite

- `opentoolbox/tools/media/essentiels.py:38-42`
- `opentoolbox/app.py:1092-1106`

```python
# media/essentiels.py:40-42 — ni timeout, ni enregistrement auprès du Job
p = subprocess.run(ffmpeg_safe([exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                                str(path)]),
                   capture_output=True, text=True, encoding="utf-8", errors="replace", **_popen_kwargs())
```

```python
# app.py:1099-1104 — à la fermeture : on annule, on masque, puis on réessaie toutes les 200 ms, sans fin
for j in running:
    j.cancel()
self.hide()
self._close_timer = QTimer(self, interval=200)
self._close_timer.timeout.connect(self.close)
```

**Risque.** `probe()` est appelé par la plupart des outils vidéo et audio. Si `ffprobe` bloque (fichier piégé, lecteur
réseau, fichier en cours d'écriture), `Job.cancel()` ne peut pas le tuer : il ne passe pas par `Job.exec_cmd`, qui
enregistre `self._proc`. La fermeture masque alors la fenêtre et le processus reste vivant indéfiniment, invisible si
l'icône de la zone de notification est désactivée. Les regex de M1 mènent au même résultat. Scénario déduit du code, non
reproduit.

**Correctif proposé.**

```python
# avant
p = subprocess.run(ffmpeg_safe([...]), capture_output=True, text=True, encoding="utf-8", errors="replace",
                   **_popen_kwargs())

# après : délai maximal (et, mieux, passer par job.exec_cmd quand un job existe, pour l'annulation)
try:
    p = subprocess.run(ffmpeg_safe([...]), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120, **_popen_kwargs())
except subprocess.TimeoutExpired:
    raise ToolError(tr("ffprobe ne répond pas (plus de 2 min) : fichier illisible ou inaccessible."))
```

Dans `closeEvent`, ajouter un délai maximal (par exemple 30 s) au-delà duquel on propose « Forcer la fermeture »
(`os._exit` après avoir tué les processus enfants connus).

#### M4. CI : chaque exécution télécharge FFmpeg, et macOS bloque la release

- `.github/workflows/build.yml:104-106` (FFmpeg téléchargé à chaque exécution des tests, sur les trois systèmes)
- `.github/workflows/build.yml:94` et `:154` (`needs: [build, tests]` : les tests macOS conditionnent la release)

**Risque.** Constaté sur l'exécution 49534000187 (tag v1.10.3) :

1. le job `tests (macos-15)` a échoué au téléchargement de FFmpeg (`nodename nor servname provided`, panne DNS chez
   GitHub) ;
2. il a ensuite été annulé deux fois, faute de machine macOS (« capacity constraints ») ;
3. la release a attendu environ une heure alors que les 8 autres jobs avaient réussi.

Le README annonce « Linux · Windows » : macOS bloque pourtant la publication.

**Correctif proposé.**

```yaml
# avant
- name: FFmpeg (téléchargement vérifié par empreinte)
  run: |
    python -c "from opentoolbox.core import Job; ..."

# après : cache par version figée (l'empreinte reste vérifiée à l'installation)
- uses: actions/cache@<commit>  # v4
  with:
    path: ~/.otb-ffmpeg
    key: ffmpeg-${{ runner.os }}-${{ hashFiles('opentoolbox/checksums.py') }}
- name: FFmpeg
  env: { OPENTOOLBOX_DATA_DIR: ~/.otb-ffmpeg }
  run: python -c "..."
```

Côté release : ne pas faire dépendre la publication de macOS (matrice `tests` séparée avec `continue-on-error` pour
macOS), ou relancer automatiquement un job annulé pour manque de machines.

### 🟡 Mineur

#### m1. L'outil IMC répond en français dans l'interface anglaise (bug vérifié)

- `opentoolbox/tools/utilitaires/calculs_fr.py:427-458` (`BodyCalc`, sans `french_only`)
- `opentoolbox/tools/utilitaires/calculs_fr.py:83-87` (`num()` toujours à la française)

Vérifié avec `set_language("en")` : le nom s'affiche « BMI and calorie needs », mais le résultat reste
`IMC : 22,9  (corpulence normale)`, `Métabolisme de base : 1 458 kcal / jour`… Les textes ne passent pas par `tr()` et
`num()` ignore la langue, contrairement à `i18n.num()`. L'outil recette, dans le même fichier, est correct en anglais.

```python
# avant
f"IMC : {num(bmi, 1)}  ({label})",

# après
tr("IMC : {v}  ({label})", v=fmt_num(round(bmi, 1)), label=tr(label)),   # fmt_num suit la langue
```

#### m2. Archives : aucune limite de taille à la décompression (bombe de décompression)

- `opentoolbox/tools/fichiers/essentiels.py:600-604` (`.gz`, `.bz2` ou `.xz` seul), `:615` (tar), `:628` (zip)

```python
# fichiers/essentiels.py:603-604
with single[ext](path, "rb") as src, open(target, "wb") as dst:
    shutil.copyfileobj(src, dst)
```

**Risque.** Un `.xz` de quelques Mo peut produire des centaines de Go : le disque se remplit, et les autres programmes
de l'utilisateur échouent. Le dossier de travail est bien supprimé en cas d'échec, mais seulement une fois le disque
plein. Le cas se présente aussi si une IA passe l'archive via le serveur MCP. Les chemins, eux, sont bien contrôlés :
`filter="data"` pour tar, et zipfile neutralise `..`.

```python
# après : copie bornée par l'espace libre (ou un ratio maximal par rapport à l'archive)
limit = shutil.disk_usage(dest).free - 1 << 30   # garder 1 Go libre
done = 0
while chunk := src.read(1 << 20):
    done += len(chunk)
    if done > limit:
        raise ToolError(tr("archive anormalement grande une fois décompressée : extraction arrêtée."))
    dst.write(chunk)
    job.check()
```

Pour zip et tar, additionner `ZipInfo.file_size` et `TarInfo.size` avant d'extraire et comparer à l'espace libre.

#### m3. Commentaire de sécurité inexact sur l'extraction ZIP

- `opentoolbox/tools/fichiers/essentiels.py:628`

```python
z.extractall(dest, pwd=pw.encode() if pw else None)  # noqa: S202 (filter="data")
```

`zipfile.ZipFile.extractall` n'a pas de paramètre `filter` : le `noqa` justifie la ligne par une protection qui
n'existe pas. L'extraction reste sûre (zipfile retire les chemins absolus et les `..`), mais le commentaire induit un
relecteur en erreur.

```python
# après
z.extractall(dest, pwd=...)  # noqa: S202 (zipfile retire les chemins absolus et les « .. » à l'extraction)
```

#### m4. Code mort

- `opentoolbox/core/widgets.py:209-210` : une méthode `create_widget` se trouve **à l'intérieur** de la fonction
  `clipboard_is_secret`, après son `return` (reste d'un déplacement de la classe `Tool`) :

```python
def clipboard_is_secret(md) -> bool:
    ...
    return False

    def create_widget(self) -> QWidget:   # jamais atteint
        raise NotImplementedError
```

- `opentoolbox/tools/fichiers/essentiels.py:467-487` (`safe_untar`) et `:618-619` (`except TypeError`) : ce code est
  décrit « pour les Python sans filter= ». **Correction après vérification par les tests** : ce n'est pas du code
  mort. Sous Python 3.12, `shutil.unpack_archive(..., filter="data")` lève `TypeError` pour un `.zip` tronqué (le
  décompresseur zip de shutil n'accepte pas `filter`), et c'est ce `except` qui le transformait en refus. Le
  commentaire était trompeur, et le chemin passait par une fonction tar pour un zip.

**Correctif** : supprimer `create_widget` ; pour l'archive illisible, refuser explicitement au lieu de passer par `TypeError`.

#### m5. Téléchargeur vidéo : écrit directement dans la destination

- `opentoolbox/tools/media/essentiels.py:844`

```python
"outtmpl": str(out / "%(title).150B [%(id)s].%(ext)s"),
```

Contrairement à `run_batch`, qui ne publie que des fichiers complets, yt-dlp écrit directement dans le dossier de
résultats. En cas d'annulation ou d'échec, des fichiers `.part` ou `.ytdl` restent probablement sur place : c'est le
comportement par défaut de yt-dlp, non reproduit ici. **Correctif** : télécharger dans `tempfile.mkdtemp(dir=out,
prefix=STAGE_PREFIX)`, puis déplacer comme `_publish`.

#### m6. Pas de permissions par défaut dans la CI

- `.github/workflows/build.yml:1-10` : aucun bloc `permissions:` global ; seul `release` déclare les siennes
  (`:156-159`).

Les jobs `tests` et `build`, qui exécutent le code du dépôt à chaque envoi, reçoivent alors les droits par défaut du
jeton, qui dépendent du réglage du dépôt. `mirror.yml` le fait correctement.

```yaml
# après, en tête de build.yml
permissions:
  contents: read
```

#### m7. Outils de CI hors du verrou

- `.github/workflows/build.yml:109` et `:149` : `pip install ruff==0.17.7` et `mypy==1.20.0`, sans empreinte.
- `build_windows.ps1:15` : `pip install --upgrade pip`, version non figée.
- Pas de `.github/dependabot.yml` (vérifié) et pas de `pip-audit` en CI : une CVE dans une dépendance verrouillée ne
  serait signalée par rien.

**Correctif** : ajouter un extra `dev` (ruff, mypy, pip-audit) au calcul de `requirements.lock`, installer avec
`--require-hashes`, et ajouter une étape `pip-audit -r requirements.lock`.

#### m8. Typage vérifié sur 9 fichiers sur 64

- `pyproject.toml` (`[tool.mypy] files = [...]`) ; 350 erreurs sur le reste du paquet.

Les échantillons examinés sont des faux positifs (`Optional` non affiné, stubs Qt), mais ce bruit empêche d'étendre la
vérification. **Correctif** : ajouter les modules un par un (d'abord `tools/fichiers`, `tools/pdf`) avec un
`# type: ignore[code]` ciblé là où Qt est en cause.

### 🔵 Suggestions

#### s1. Logique métier enfermée dans les pages Qt

`opentoolbox/tools/media/essentiels.py:801-897` (complexité 26) : tout le téléchargement (options yt-dlp, crochets,
reprise d'erreurs) vit dans une fonction imbriquée `work` d'une méthode de `QWidget`. Rien de cela n'est testable sans
interface. `docs/ARCHITECTURE.md` recommande pourtant des fonctions pures au niveau du module. Même constat pour les
gros modules : `texte/outils.py` (1 367 lignes), `app.py` (1 294), `fichiers/essentiels.py` (1 134).

#### s2. Cinq fonctions de formatage des nombres

`i18n/__init__.py:90 num`, `utilitaires/calculs_fr.py:83 num`, `utilitaires/essentiels.py:85 fmt_num`,
`utilitaires/sciences.py:22 n`, `utilitaires/calculatrices.py:26 money` (et `calculs_fr.py:78 euros`). Elles ne
suivent pas toutes la langue de l'interface : c'est la cause de m1. **Suggestion** : une seule fonction dans `i18n`,
`fmt_num(x, dec=None)`.

#### s3. Attribut privé du `Job` manipulé par les outils

`opentoolbox/tools/ai.py:68` et `:81` (`job._proc = proc`, `job._proc = None`). C'est le seul moyen d'obtenir
l'annulation pour un processus lu en flux. **Suggestion** : une méthode publique `Job.popen(args, **kw)`
(gestionnaire de contexte qui enregistre et nettoie le processus), qui resservirait aussi pour M3.

#### s4. Connexion fragile à `aboutToQuit`

`opentoolbox/core/widgets.py:153` : `app.aboutToQuit.connect(lambda: self._save_timer.isActive() and self._save())`
capture `self` dans un signal global. Aujourd'hui, toutes les `OptionsForm` avec `memory_key` vivent jusqu'à la sortie
(pages jamais détruites, vérifié). Un formulaire mémorisé créé puis détruit appellerait pourtant un objet C++ supprimé à
la fermeture. **Suggestion** : `app.aboutToQuit.connect(self._flush)` (méthode d'un `QObject`, déconnectée
automatiquement à sa destruction).

#### s5. Microsoft Office et documents non fiables (à vérifier)

`opentoolbox/tools/documents/office_bridge.py:46-50` : macros forcées désactivées et ouverture en lecture seule, c'est
bien. Je n'ai pas vérifié si Word charge un modèle distant (`attachedTemplate`) ou des images liées à l'ouverture : ce
vecteur connu peut fuiter l'empreinte NTLM. Le serveur MCP désactive déjà Office pour cette raison
(`mcp_server.py:776-777`) ; une option « LibreOffice seulement pour les fichiers reçus » serait cohérente côté
interface.

#### s6. Expérience contributeur

- Les tests sont des scripts maison, pas des tests pytest : pas de sélection fine (`-k`), pas de rapport de
  couverture, et `options_test.py` dure plusieurs dizaines de minutes. Un fichier `conftest.py` qui transforme chaque
  outil en cas paramétré (`pytest.mark.parametrize` sur `load_all()`) garderait la logique actuelle et ouvrirait
  pytest, xdist et la couverture.
- Code, identifiants, commentaires et messages de commit sont en français : c'est un choix assumé, mais un frein pour
  les contributeurs internationaux. `CONTRIBUTING.md` est bilingue, ce qui aide ; un glossaire des modules
  (`essentiels`, `calculs_fr`, `effacement`…) dans `ARCHITECTURE.md` en anglais aiderait aussi.
- Pas d'extra `dev` dans `pyproject.toml` : le contributeur doit deviner qu'il faut installer ruff et mypy aux bonnes
  versions (elles ne figurent que dans `build.yml`).
- Pas de modèle de pull request ni de code de conduite (seul `.github/ISSUE_TEMPLATE/bug.md` existe).

---

## 3. Plan d'action (classé par rapport impact / effort)

| # | Action | Réf. | Effort |
|---|---|---|---|
| 1 | Bloc `permissions: contents: read` en tête de `build.yml` | m6 | S |
| 2 | Plafond de fichiers dans `FileList._add_paths` (comme `app.py:215`) | M2 | S |
| 3 | `timeout=` sur `probe()` et délai maximal de fermeture dans `closeEvent` | M3 | S |
| 4 | Cache de FFmpeg en CI ; release qui ne dépend plus de la disponibilité de macOS | M4 | S |
| 5 | Délai maximal sur les regex de l'utilisateur (module `regex` ou exécution hors du thread de l'interface) | M1 | M |
| 6 | IMC traduit, puis une seule fonction de formatage des nombres | m1, s2 | S → M |
| 7 | Limite de taille à la décompression (zip, tar, gz/bz2/xz) | m2 | M |
| 8 | `pip-audit` et Dependabot ; ruff et mypy dans le verrou | m7 | S |
| 9 | `Job.popen()` public, adopté par `ai.py` et `probe()` | s3, M3 | M |
| 10 | Étendre mypy module par module ; sortir la logique des pages Qt (téléchargeur vidéo d'abord) | m8, s1 | L |

## 4. Quick wins (moins de 15 minutes chacun)

- Ajouter `permissions: contents: read` en tête de `.github/workflows/build.yml` (m6).
- Supprimer `core/widgets.py:209-210`, puis `safe_untar` et le `except TypeError` de `fichiers/essentiels.py` (m4).
- Corriger le commentaire `noqa` de `fichiers/essentiels.py:628` (m3).
- Ajouter `timeout=120` à `probe()` (`media/essentiels.py:40`) (M3, première moitié).
- Plafonner `rglob` dans `FileList._add_paths` (`core/widgets.py:494`) (M2).
- Ajouter `.github/dependabot.yml` (écosystèmes `pip` et `github-actions`) (m7).
- Ajouter `encoding="ascii"` à `tools/systeme/essentiels.py:548` (le seul `read_text()` sans encodage du paquet).
