<p align="center">
  <b>Français</b> · <a href="README.en.md">English</a>
</p>

<p align="center">
  <img src="docs/banner.png" alt="OpenToolbox : 251 outils pour vos PDF, images, vidéos, documents et fichiers, avec IA hors ligne" width="100%">
</p>

<p align="center">
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases/latest"><img src="https://img.shields.io/github/v/release/RAMEENZ/OpenToolbox?label=version&color=4f46e5" alt="Version"></a>
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases"><img src="https://img.shields.io/github/downloads/RAMEENZ/OpenToolbox/total?label=t%C3%A9l%C3%A9chargements&color=9333ea" alt="Téléchargements"></a>
  <img src="https://img.shields.io/badge/plateformes-Windows%20%7C%20macOS%20%7C%20Linux-2563eb" alt="Windows | macOS | Linux">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/RAMEENZ/OpenToolbox?label=licence&color=16a34a" alt="Licence MIT"></a>
  <a href="https://github.com/RAMEENZ/OpenToolbox/actions/workflows/build.yml"><img src="https://github.com/RAMEENZ/OpenToolbox/actions/workflows/build.yml/badge.svg" alt="Construction"></a>
</p>

<h1 align="center">OpenToolbox</h1>

<p align="center">
<b>251 outils</b> de bureau en français et en anglais, pour Windows, macOS et Linux.<br>
Fusionnez des PDF, redimensionnez des photos par lots ou transcrivez un enregistrement sur votre ordinateur.<br>
L’application est gratuite, sans compte et sans publicité.
</p>

<p align="center">
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-windows.zip"><img src="https://img.shields.io/badge/T%C3%A9l%C3%A9charger-Windows-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Télécharger pour Windows"></a>
  &nbsp;
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-macos-arm64.zip"><img src="https://img.shields.io/badge/T%C3%A9l%C3%A9charger-macOS-000000?style=for-the-badge&logo=apple&logoColor=white" alt="Télécharger pour macOS"></a>
  &nbsp;
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-linux-x86_64.tar.gz"><img src="https://img.shields.io/badge/T%C3%A9l%C3%A9charger-Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Télécharger pour Linux"></a>
</p>

---

**[Installation](#installation)** · [Premiers pas](#premiers-pas) · [Catalogue par catégorie](docs/OUTILS.md) ·
[Depuis les sources](#lancer-depuis-les-sources) · [Architecture](#architecture) · [Contribuer](CONTRIBUTING.md)

## Premiers pas

Ouvrez **OpenToolbox**, puis utilisez **Ctrl+K** pour chercher un outil. Vous pouvez aussi déposer des fichiers
sur l’accueil pour afficher les outils compatibles.

| À faire | Étapes | Résultat |
|---|---|---|
| Assembler deux PDF | Ouvrez **Fusionner des PDF**, déposez les deux fichiers, faites-les glisser dans l’ordre souhaité et cliquez sur **Lancer**. | Avec le nom proposé, vous obtenez `Fusion.pdf`. |
| Préparer des photos pour le Web | Dans **Redimensionner des images**, choisissez **Plus grand côté**, entrez `1600` et lancez le lot. | Une photo de 4 800 × 3 200 px passe à 1 600 × 1 067 px. Les petites images gardent leur taille par défaut. |
| Mettre du JSON en forme | Dans **Formateur JSON**, collez `{"b":2,"a":1}` et cochez **Trier les clés**. | Le texte indenté commence par la clé `a` et se met à jour pendant la saisie. |

**Où sont mes fichiers ?** Par défaut, les résultats vont dans un dossier daté par outil sous
`Téléchargements/OpenToolbox` (ou `OpenToolbox` dans votre dossier personnel si le dossier de téléchargement
est absent). **Fichier › Ouvrir le dossier des résultats** ouvre ce dossier de base. Dans **Préférences**
(`Ctrl+,`), vous pouvez changer son emplacement ou enregistrer à côté des originaux. En cas de doublon,
la fusion suivante crée par exemple `Fusion (2).pdf`.

## ✨ Pourquoi OpenToolbox ?

| | |
|---|---|
| 🔒 **Traitement local** | L’application traite vos fichiers sur votre ordinateur, sans télémétrie. Si vous connectez un assistant externe, il reçoit les résultats des outils qu’il appelle. |
| 📦 **Archive complète** | FFmpeg, 7-Zip, l’OCR, LibreOffice et des modèles d’IA sont inclus. Le symbole 🌐 signale les outils qui ont besoin d’Internet. |
| 🧰 **251 outils, une seule application** | PDF, images, vidéo, audio, documents, texte, fichiers, système et calculs du quotidien. |
| ⚡ **Simple et rapide** | Glissez vos fichiers, l'application propose les bons outils. Traitement par lots, progression et annulation. |
| 🇫🇷 **Pensé en français** | Nombres en toutes lettres, TVA, IBAN/SIRET, jours fériés, salaire brut ↔ net, factures… |
| 🌍 **Français ou anglais** | Interface en français ou en anglais (*English interface*) : Préférences › Langue. |
| 🌓 **Clair ou sombre** | Suit le thème de votre système, ou choisissez-le. |

## 📸 Aperçu

<p align="center">
  <img src="docs/screenshots/home-light.png" width="49%" alt="Accueil (thème clair)">
  <img src="docs/screenshots/home-dark.png" width="49%" alt="Accueil (thème sombre)">
</p>

| Fusionner des PDF | Convertir des vidéos |
|---|---|
| ![Fusionner des PDF](docs/screenshots/pdf-merge.png) | ![Convertir des vidéos](docs/screenshots/video.png) |
| **Filtres photo** | **Simulateur de prêt** |
| ![Filtres photo](docs/screenshots/images.png) | ![Simulateur de prêt](docs/screenshots/loan.png) |

## 🧰 Les outils

Explorez les huit catégories ci-dessous ou consultez le [catalogue généré depuis le registre](docs/OUTILS.md).
Il indique le rôle de chaque outil, son identifiant, sa disponibilité via MCP et son éventuel besoin de connexion.

<details>
<summary><b>📄 PDF</b> — 40 outils</summary>

fusionner, découper, extraire/réordonner, supprimer des pages, inverser, pivoter, compresser, protéger (AES-256), retirer le mot de passe, PDF ↔ images, extraire le texte, métadonnées (supprimer / modifier titre et auteur), informations, numéroter les pages, filigrane, OCR, plusieurs pages par feuille, livret à plier, uniformiser le format (A4…), signer avec une image, extraire les images, rogner les marges, pages blanches (supprimer / insérer), noir et blanc, aplatir, réparer, comparer deux versions, **caviarder** (IBAN, e-mails, noms…), **remplir un formulaire** (et en série depuis un CSV), **signets** (créer, modifier, découper par chapitre), **tableaux vers Excel**, insérer un PDF dans un autre, en-têtes et pieds de page, **annoter** (surligner, tampon PAYÉ / COPIE, note), **vérifier une signature électronique**, **PDF/A** (archivage), **scanner de documents** (photos au téléphone → PDF redressé et consultable)

</details>
<details>
<summary><b>🖼️ Images</b> — 31 outils</summary>

convertir (PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF, ICO ; HEIC en entrée), redimensionner, compresser, pivoter, supprimer l'EXIF/GPS, ajuster, informations, filigrane, collage, recadrer, icônes d'application, OCR, GIF/WebP animé, découper en grille, embellir une capture d'écran, SVG → PNG, filtres (sépia, vintage, dessin, bichromie…), fond uni → transparent, texte / mème / légende, comparer deux images, art ASCII, Base64, galerie web, **photo d'identité** (35 × 45, passeport, visa ; planche 10 × 15), **flouter / masquer des zones**, 🤖 **retirer l'arrière-plan** (IA), 🤖 **agrandir ×2 / ×4** (IA), 🤖 **gomme magique** (effacer un objet ou une personne, IA), 🤖 **coloriser une photo noir et blanc** (IA), yeux rouges et horizon penché, **kit favicon** pour un site web

</details>
<details>
<summary><b>🎬 Vidéo et audio</b> — 45 outils</summary>

convertir, compresser, couper, extraire l'audio, couper le son, remplacer la bande son, vidéo → GIF, redimensionner, pivoter/recadrer, vitesse, fusionner, extraire des images, sous-titres incrustés, planche contact, télécharger (yt-dlp), filigrane / logo, inverser, boucle, stabiliser, réduire le grain, fréquence d'images, fondus, musique de fond, diaporama photos → vidéo, convertir l'audio, nettoyer l'audio, fusionner l'audio, normaliser / amplifier le volume, fondu audio, tonalité, inverser, sonnerie (MP3/OGG/M4R iPhone), forme d'onde / spectrogramme, tags et pochette, découper aux silences, informations, **enregistreur d'écran**, **dictaphone**, **timelapse**, 🤖 **transcrire la parole en texte ou sous-titres** (Whisper, IA), 🤖 **sous-titres automatiques** (traduits, incrustés), 🤖 **séparer la voix et la musique** (karaoké, IA), chapitres par changements de scène, **préparer un podcast** (−16 LUFS, tags, pochette), **compresser pour une taille donnée** (8, 16, 25 Mo…)

</details>
<details>
<summary><b>📝 Documents</b> — 17 outils</summary>

Office → PDF, conversions bureautiques, PDF → Word, Markdown → PDF/HTML, **factures et devis**, texte/HTML → PDF, CSV → Excel (.xlsx), extraire le texte (Word, PowerPoint, EPUB, HTML), décaler / convertir des sous-titres, publipostage (CSV + modèle → PDF), **livre numérique EPUB** (Markdown, texte, HTML), 🤖 **traduire des fichiers** (texte, Markdown, sous-titres ; IA hors ligne), **facture électronique Factur-X** (EN 16931, réforme 2026), comparer deux documents (Word, PDF), tableur en PDF imprimable, page web enregistrée → PDF ou EPUB, 🤖 **résumer un document** (IA hors ligne)

</details>
<details>
<summary><b>🔤 Texte et dév.</b> — 48 outils</summary>

JSON, Base64, URL, liens de pistage, casse, nettoyage, lignes, compteur de mots, Unicode, hash, JWT, timestamps, mots de passe, UUID, Lorem ipsum, regex, diff, couleurs, QR code, CSV ↔ JSON/Markdown/XML, entités HTML, échappement (JSON, SQL, shell…), slug, morse, César/ROT13/Vigenère/Rail Fence, chiffres romains, bases numériques, nombres en toutes lettres (chèques), YAML/TOML ↔ JSON, formateur SQL, extraction (e-mails, liens, téléphones, IBAN…), rechercher/remplacer, épeler (Anatole, Alpha…), texte stylé pour réseaux sociaux, chmod, sous-réseaux CIDR, codes HTTP, vérification IBAN/SIRET/carte/n° de sécu/TVA, chiffrer un message, cron, données de test fictives, tirage au sort, **codes-barres**, Punycode (domaines accentués), **.htpasswd et Basic Auth**, **carte de visite vCard**, 🤖 **traducteur hors ligne** (7 langues, IA)

</details>
<details>
<summary><b>🗂️ Fichiers</b> — 19 outils</summary>

renommage par lot, doublons, ZIP, extraction d'archives, ranger un dossier, espace disque, chiffrement (AES-256-GCM), découper/recoller, comparer deux dossiers, dossiers vides, exporter l'arborescence, identifier le vrai type d'un fichier, classer des photos par date (EXIF), réparer l'encodage (accents cassés), rechercher/remplacer dans des fichiers, fusionner des fichiers texte/CSV, **effacement sécurisé**, **chaîne d'actions** (enchaîner plusieurs outils, chaînes mémorisées), **tester une clé USB ou carte SD** (fausse capacité)

</details>
<details>
<summary><b>🖥️ Système</b> — 18 outils</summary>

rester éveillé, pixels morts / nettoyage du clavier, vitesse du disque, vitesse Internet, informations système, presse-papiers, synthèse vocale, outils réseau, gestionnaire de processus et ports ouverts, test des haut-parleurs / générateur de son, test du micro, test de la webcam, test du clavier, **programmes au démarrage**, **nettoyer les fichiers temporaires**, **logiciels installés** (export, désinstallation), **santé des disques** (SMART), **mots de passe Wi-Fi enregistrés** (et QR code de partage)

</details>
<details>
<summary><b>🧰 Utilitaires</b> — 33 outils</summary>

convertisseur d'unités, calculateur de dates, calculatrice, calculs du quotidien (TVA, pourcentages, addition, trajet, salaire brut ↔ net), simulateur de prêt et d'épargne, horloge mondiale, minuteur / chronomètre / Pomodoro, bloc-notes, ratio et résolution, **impôt sur le revenu** (barème 2026), **frais kilométriques**, **congés payés**, **indemnité de licenciement / rupture conventionnelle**, **révision de loyer (IRL)**, **IMC et calories**, **recette : ajuster les quantités**, simulateurs **chômage (ARE)**, **retraite**, **prime d'activité**, **coût d'un salarié**, **micro-entreprise ou SASU**, **plus-value immobilière**, **frais de notaire**, **partage de dépenses** entre amis, **coût d'un trajet**, arithmétique (PGCD, facteurs premiers, équations du 2nd degré), **statistiques d'une série**, **code couleur des résistances**, petits calculs de physique (loi d'Ohm, orage, chute libre, demi-vie), **lever et coucher du soleil, phase de la Lune**, **compter ses heures de pointage**, **voiture électrique : recharge et coût**, **événement de calendrier (.ics)**

</details>

## Installation

### Prérequis

Les archives complètes contiennent Python et les composants de base. Choisissez celle de votre plateforme,
[vérifiez le téléchargement](#vérifier-le-téléchargement-recommandé) puis extrayez **toute l’archive** avant
de lancer l’application. Gardez l’exécutable avec ses dossiers de ressources.
Pour développer, suivez plutôt les [instructions Python](#lancer-depuis-les-sources).

### Windows
1. Téléchargez **[OpenToolbox-windows.zip](https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-windows.zip)**.
2. Clic droit › **Extraire tout**, puis lancez `OpenToolbox.exe` dans le dossier extrait.

> Windows peut afficher un avertissement SmartScreen. Vérifiez la provenance et l’empreinte de l’archive
> avant d’autoriser l’exécution. En cas de différence, supprimez l’archive.

### macOS (Apple Silicon, macOS 15 ou plus récent)
1. Téléchargez **[OpenToolbox-macos-arm64.zip](https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-macos-arm64.zip)**
   et ouvrez-le : **OpenToolbox.app** apparaît. Faites-le glisser dans le dossier **Applications**.
2. Premier lancement : l'application n'étant pas signée par Apple (la signature est payante), macOS affiche
   « Apple ne peut pas vérifier… ». Cliquez sur **Terminé**, puis ouvrez **Réglages Système › Confidentialité et
   sécurité**, descendez jusqu'à « OpenToolbox a été bloqué » et cliquez sur **Ouvrir quand même** (une seule fois).

Microsoft Office pour Mac n'est pas piloté : les conversions passent par LibreOffice, inclus.

### Linux
1. Téléchargez **[OpenToolbox-linux-x86_64.tar.gz](https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-linux-x86_64.tar.gz)** et décompressez-le.
2. Lancez `OpenToolbox/OpenToolbox`, ou exécutez `OpenToolbox/install.sh` pour l'ajouter au menu des
   applications (sans `sudo` ; `install.sh --remove` pour le retirer).

Construit sur Ubuntu 22.04 : fonctionne sur la plupart des distributions récentes en 64 bits (x86_64).

### Vérifier le téléchargement (recommandé)
OpenToolbox ouvre vos PDF et fichiers personnels : avant le premier lancement, vérifiez que l'archive est bien
celle publiée par le projet. Les empreintes SHA-256 sont affichées sur la [page de la version](https://github.com/RAMEENZ/OpenToolbox/releases/latest)
et dans `SHA256SUMS.txt`.

1. **Empreinte** (détecte un fichier abîmé ou modifié pendant le téléchargement) : comparez le résultat avec
   l'empreinte publiée.
   - Windows (PowerShell) : `Get-FileHash .\OpenToolbox-windows.zip`
   - macOS : `shasum -a 256 OpenToolbox-macos-arm64.zip`
   - Linux : téléchargez `SHA256SUMS.txt` à côté de l'archive, puis `sha256sum -c SHA256SUMS.txt --ignore-missing`
2. **Provenance** (prouve que l'archive a été construite par GitHub Actions depuis ce dépôt, même si la page de
   la version avait été modifiée) : `gh attestation verify OpenToolbox-linux-x86_64.tar.gz -R RAMEENZ/OpenToolbox`
3. **Signature du projet** (la vérification que fait l'application avant chaque mise à jour ; OpenSSL 3) :
   enregistrez la clé publique ci-dessous dans `opentoolbox.pem`, téléchargez le fichier `.sig2` de l'archive,
   puis (macOS : `shasum -a 256` au lieu de `sha256sum`) :
   ```sh
   F=OpenToolbox-linux-x86_64.tar.gz; V=1.12.1   # nom de l'archive et numéro de la version
   printf '%s\n%s\n%s\n' "$F" "$V" "$(sha256sum "$F" | cut -d' ' -f1)" > message
   base64 -d "$F.sig2" > signature
   openssl pkeyutl -verify -pubin -inkey opentoolbox.pem -rawin -in message -sigfile signature
   ```
   « Signature Verified Successfully » : l'archive vient du projet. Clé publique (Ed25519) :
   ```
   -----BEGIN PUBLIC KEY-----
   MCowBQYDK2VwAyEAxKevDfW9Egi3r9Ot9f0zIFimlz5JJeoGnynYJ5pRs8Y=
   -----END PUBLIC KEY-----
   ```

### Mises à jour
Plus besoin de retourner sur GitHub : **Aide › Mises à jour…** télécharge la nouvelle version, vérifie sa
**signature** et son empreinte SHA-256, puis la met en place en quelques secondes au redémarrage (ou à la
fermeture, si vous préférez attendre). Réglages, favoris, composants et modèles d'IA sont conservés ; en cas de
problème, l'ancienne version est remise en place.

- **Mises à jour légères** (Windows, Linux) : quand FFmpeg, LibreOffice, l'OCR et les modèles n'ont pas changé,
  seule l'application est téléchargée (moins de 0,5 Go au lieu de 1,8 Go) ; les composants déjà installés sont
  réutilisés sans copie ni place en plus. Sur Mac, l'application étant signée d'un bloc, l'archive est complète.
- **Signature** : chaque fichier publié est signé (Ed25519) avec une clé que seul le projet détient. Même si le
  compte GitHub ou une release était compromis, une version non signée par cette clé serait refusée. Les
  empreintes (`SHA256SUMS.txt`) et une attestation de provenance GitHub accompagnent chaque version.
- Depuis la 1.8.6 ou avant, la mise à jour intégrée ne fonctionne pas : téléchargez la nouvelle version une fois
  à la main ; les suivantes se feront depuis l'application.

Au premier lancement, OpenToolbox vous demande s'il peut vérifier lui-même, une fois par jour, qu'une nouvelle
version existe : seule la liste des versions publiées sur GitHub est consultée, rien n'est envoyé ni installé sans
votre accord. Piloté par une IA (MCP), il ne vérifie jamais rien.

## 🧩 Tout est inclus

Un seul téléchargement : rien d'autre à installer, et **247 des 251 outils fonctionnent sans Internet** dès le
premier lancement. Les 4 outils qui ont besoin d'Internet sont marqués 🌐 dans l'application : téléchargement de
vidéo, test de débit, outils réseau (ping, DNS, ports, sites web) et séparation voix / musique (son modèle se
télécharge à la première utilisation, voir plus bas).

**Vérifié avant chaque version, réseau coupé.** `tests/offline_test.py` lance la version compilée sous Linux dans
un espace réseau vide (`unshare -rn` : ni l'application, ni FFmpeg, LibreOffice ou Tesseract n'ont de réseau), et
bloque en plus toute connexion ouverte depuis Python en notant l'outil qui l'a tentée. Avec les composants et
modèles livrés, chaque outil est lancé sur des fichiers d'essai, chaque page interactive est construite puis
remplie, et la fenêtre principale ouvre chaque outil. Une seule tentative de connexion, ou un seul outil en échec,
bloque la publication. Pour le vérifier vous-même : `python tests/offline_test.py --app <dossier d'OpenToolbox>`,
ou plus simplement, coupez le Wi-Fi.

Ce que ce test ne couvre pas : les pages qui utilisent du matériel (webcam, micro, haut-parleurs, écran) sont
construites sans être actionnées, et les boutons des pages interactives ne sont pas cliqués. Les réglages
facultatifs « modèle plus gros » ou « autre langue » téléchargent leur modèle la première fois qu'on les choisit.

| Composant | Sert à | Dans la version téléchargée |
|---|---|---|
| FFmpeg | vidéo et audio | ✅ inclus |
| 7-Zip | archives 7Z, RAR, ZIP protégés | ✅ inclus |
| Tesseract (OCR) | lire le texte des scans et images | ✅ inclus, 28 langues |
| LibreOffice | Word, Excel, PowerPoint, OpenDocument ↔ PDF | ✅ inclus |
| Microsoft Office | les mêmes conversions, au rendu le plus fidèle | 🔎 **détecté automatiquement** sous Windows : s'il est installé, Word, Excel et PowerPoint sont utilisés en priorité (macros désactivées, fichiers ouverts en lecture seule) |
| Modèles d'IA | transcription (Whisper), détourage, agrandissement, gomme magique, colorisation, résumé (Qwen2.5), traduction français ↔ anglais | ✅ inclus (un modèle par outil) |
| Modèles plus gros | transcription précise, résumé 1,5B, traduction espagnol, allemand, italien, portugais, néerlandais | ➕ facultatifs : **Aide › Composants**, seulement à votre demande |
| Séparation voix / musique | modèle Kim Vocal 2 (Ultimate Vocal Remover) | ➕ téléchargé à la première utilisation, depuis le dépôt d'Ultimate Vocal Remover : son auteure n'a publié aucune licence, OpenToolbox ne peut donc pas le redistribuer |

### 🔒 Sécurité et confidentialité

- Les conversions sont effectuées sur votre ordinateur. Si vous activez MCP, l’assistant reçoit les résultats
  demandés, qui peuvent inclure du texte extrait de vos fichiers.
- Les seules connexions sont celles que vous demandez : outils réseau (test de débit, téléchargement de vidéo,
  vérification de site), vérification des mises à jour (avec votre accord) et modèles facultatifs.
- **Les composants et modèles téléchargés sont vérifiés** par leur empreinte SHA-256, à une adresse figée. Un fichier modifié
  ou inattendu est refusé et supprimé. Si l'adresse d'origine d'un composant disparaît, une copie de secours
  hébergée par le projet est utilisée, vérifiée par la même empreinte.
- Les **mises à jour** doivent porter la signature du projet (voir « Mises à jour ») : sinon, elles sont refusées.
- Documents Office convertis **sans exécuter leurs macros** et sans charger d'image ou de lien distant ; vidéos
  lues sans suivre les liens qu'elles contiennent (playlists piégées) ; archives extraites sans pouvoir écrire
  hors du dossier choisi.
- Piloté par une IA (MCP), OpenToolbox n'accède **jamais** au réseau : adresses web et partages réseau refusés.
  Par défaut, l'IA n'accède qu'à vos dossiers Documents, Bureau, Téléchargements, Images, Vidéos et Musique
  (et au dossier des résultats) ; vous pouvez choisir d'autres dossiers, ou lever la limite.
  Si vous limitez l’accès à une liste de dossiers, incluez le dossier des résultats ou indiquez à l’assistant
  une destination `output_dir` autorisée. Cette règle vaut aussi pour les résultats datés.

## 🎯 Ergonomie

- **Recherche rapide (Ctrl+K)** depuis n'importe où : outils et commandes, résultats classés, fautes de frappe
  et synonymes tolérés (« conpresser », « enlever le fond »). Flèches pour choisir, Entrée pour ouvrir.
- **Accueil en cartes** avec une sélection **« Pour commencer »** de dix outils au premier lancement, puis vos
  **favoris** (★ ou Ctrl+D) et **outils récents**.
- **Déposez des fichiers n'importe où** dans la fenêtre : l'application propose les outils compatibles.
  Fonctionne aussi avec « Ouvrir avec… ».
- **Réglages mémorisés** pour chaque outil (sauf les mots de passe), **résultats cliquables**, notification à la
  fin des longs traitements.
- Résultats dans un **dossier daté** ou **à côté des fichiers d'origine** (Préférences, Ctrl+,).
- **Icône dans la zone de notification** : favoris, « Rester éveillé » en un clic, fonctionnement en arrière-plan.

## 🤖 Utiliser OpenToolbox depuis une IA (MCP)

OpenToolbox fonctionne entièrement en local. **Seulement si vous le souhaitez**, il peut aussi servir d'outil à un
assistant IA — Claude, ChatGPT, Mistral ou un modèle local — grâce au protocole [MCP](https://modelcontextprotocol.io) :
l'assistant lance OpenToolbox **sur votre ordinateur** pour fusionner des PDF, convertir des vidéos, transcrire un
enregistrement, redimensionner des images…

Ouvrez **Aide › Connecter à une IA (MCP)…**, choisissez votre assistant et copiez la configuration proposée :

| Assistant | Configuration |
|---|---|
| Claude Code | `claude mcp add --scope user opentoolbox -- /chemin/vers/OpenToolbox --mcp` |
| Claude Desktop | bloc `mcpServers` dans `claude_desktop_config.json` (Réglages › Développeur) |
| ChatGPT de bureau / Codex | `codex mcp add opentoolbox -- /chemin/vers/OpenToolbox --mcp` (ou `~/.codex/config.toml`) |
| Mistral Vibe | `vibe mcp add opentoolbox --transport stdio --command /chemin/vers/OpenToolbox --arg=--mcp` |
| Autres (Cursor, LM Studio, Jan…) | `{ "mcpServers": { "opentoolbox": { "command": "/chemin/vers/OpenToolbox", "args": ["--mcp"] } } }` |

Les versions web (claude.ai, chatgpt.com, Le Chat dans le navigateur) ne sont pas prises en charge : elles exigent un
serveur joignable depuis Internet, ce qu'OpenToolbox refuse volontairement d'ouvrir.

**Confidentialité**

- Piloté par une IA, OpenToolbox **ne se connecte jamais à Internet** : aucun téléchargement (les composants et
  modèles d'IA s'installent depuis l'application), et toute connexion réseau est bloquée. Il ne communique qu'avec
  l'assistant, par l'entrée et la sortie standard ; aucun port n'est ouvert.
- L'assistant, lui, tourne chez son fournisseur : ce que les outils lui répondent (noms de fichiers, texte extrait,
  transcription…) lui est transmis comme le reste de la conversation. Pour que rien ne sorte, utilisez un modèle
  local (LM Studio, Jan, Ollama…).
- **Vous gardez la main** : choix des catégories accessibles ; les fichiers d'origine ne sont jamais modifiés, sauf
  si vous l'autorisez explicitement.

**Détails** : 202 outils exposés (traitement de fichiers, texte, générateurs ; pas les pages interactives).
Le mode compact (`--mcp --compact`) n'expose que 3 outils (`find_tools`, `get_tool_schema`, `run_tool`), pour les
clients qui chargent toute la liste dans leur contexte.

**Savoir exactement ce que l'assistant peut appeler** : dans **Aide › Connecter à une IA**, le bouton
**« Voir ce que l'assistant reçoit »** affiche les réponses exactes du serveur (instructions, liste des outils et
de leurs paramètres), calculées avec vos réglages, et les limites qu'OpenToolbox applique sans que l'assistant
puisse les changer (dossiers, réseau bloqué, fichiers d'origine). En ligne de commande : `OpenToolbox --mcp-preview`
(JSON ; `--compact` pour le mode compact ; un nom de fichier pour l'enregistrer, nécessaire sous Windows où l'application n'a pas de console). Un test vérifie que cet aperçu
est identique à ce que répond le vrai serveur.

## 🛠️ Pour les développeurs

### Lancer depuis les sources

Le projet déclare **Python 3.12 ou plus récent**. Utilisez **Python 3.12** pour reproduire les versions testées
sur les trois systèmes en CI. Il faut Git, `venv`, `pip` et une session graphique pour l’interface Qt.
Sous Ubuntu ou Debian, vérifiez la présence de `libegl1`, `libxkbcommon-x11-0` et `libxcb-cursor0`.

```sh
git clone https://github.com/RAMEENZ/OpenToolbox.git
cd OpenToolbox
```

**Linux et macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip install --no-deps --no-build-isolation -e .
python -m pip check
python -m opentoolbox
```

**Windows avec PowerShell** (sans activation du terminal)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m opentoolbox
```

Depuis les sources, les exécutables externes, les langues d’OCR et les modèles d’IA se gèrent dans
**Aide › Composants**. Préparez-les avant une utilisation hors connexion. Si vous avez créé l’environnement
avec `uv venv` sans `pip`, utilisez `uv pip install` et `uv pip check` dans le dossier du projet.

### Vérifier l’installation

Avec l’environnement activé (ou le chemin complet vers son Python), les commandes suivantes fonctionnent
sans ouvrir la fenêtre principale.

```sh
python -m opentoolbox --selftest autotest.txt
python packaging/tool_list.py --check
python tests/run_all.py mcp regress
```

Le rapport `autotest.txt` indique le nombre d’outils chargés, la présence du catalogue anglais, les moteurs d’IA
et l’OCR. Pour lancer la suite complète, installez aussi les outils de développement.

```sh
python -m pip install --require-hashes -r requirements-dev.lock
python -m pytest -n 4 -q
```

Les tests depuis les sources peuvent ignorer des traitements qui nécessitent un modèle absent.
Le [guide de contribution](CONTRIBUTING.md) explique comment cibler un outil ou utiliser une autre version de Python.

### Architecture

| Point d’entrée | Rôle |
|---|---|
| [`__main__.py`](opentoolbox/__main__.py) et [`app.py`](opentoolbox/app.py) | Démarrage, fenêtre PySide6, recherche et préférences. |
| [`tools/`](opentoolbox/tools/__init__.py) | Chargement des huit catégories et enregistrement des classes avec `@register`. |
| [`core/`](opentoolbox/core/) | Options `Opt`, formulaires Qt, tâches `Job` et traitement des lots par `run_batch`. |
| [`mcp_server.py`](opentoolbox/mcp_server.py) | Accès local par entrée et sortie standard, filtrage des outils et des chemins. |
| [`components.py`](opentoolbox/components.py) et [`ai_models.py`](opentoolbox/ai_models.py) | Détection et installation des composants et modèles. |
| [`tests/`](tests/) et [`packaging/`](packaging/) | Tests par outil, vérification des résultats, traductions, catalogue et construction des archives. |

Un traitement par lots passe du formulaire ou du client MCP à `run_batch`. L’outil écrit dans un dossier de
travail, puis le cœur publie les résultats sous des noms disponibles. Le [guide d’architecture](docs/ARCHITECTURE.md)
détaille le parcours d’un lot, les mises à jour et la CI. L’[audit de la version 1.12.0](docs/AUDIT.md)
recense les défauts reproduits, les corrections et les vérifications à relancer.

### Construire un exécutable

PyInstaller ne fait pas de compilation croisée : construisez chaque version **sur son système**.

- **Linux** : `./build_linux.sh` produit `dist/OpenToolbox/` avec les composants intégrés et une archive `.tar.gz`.
  L’option `--light` omet l’intégration des composants et modèles.
  `./install_linux.sh` l'installe dans le menu des applications.
- **Windows** : `powershell -ExecutionPolicy Bypass -File build_windows.ps1 -WithFFmpeg`.
- **GitHub Actions** : les tests s’exécutent sur les pull requests et les envois sur `main`. Chaque tag `v*` construit et vérifie les trois versions,
  les signe (secret `OTB_SIGNING_KEY`) et les publie dans une Release. Voir [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### Ajouter un outil

Chaque outil est une classe enregistrée avec `@register` dans `opentoolbox/tools/<catégorie>/*.py` (liste
complète : [docs/OUTILS.md](docs/OUTILS.md), générée par `python packaging/tool_list.py`) :

- `BatchTool` : liste de fichiers + options déclaratives (`Opt`) + `process()` ou `process_all()` si `combine = True`. File d'attente, progression,
  annulation et dossier de sortie sont gérés automatiquement.
- `TransformTool` : texte en entrée, résultat mis à jour en direct (`transform()`).
- `GeneratorTool` : options puis `generate()`.
- `Tool` : page entièrement personnalisée (`create_widget()`).

Les outils `BatchTool`, `TransformTool` et `GeneratorTool` sont **exposés automatiquement au serveur MCP**
(`opentoolbox/mcp_server.py`) : leurs `Opt` deviennent le schéma JSON des paramètres. Si une option modifie ou
supprime les fichiers d'origine, déclarez-la dans `modifies_inputs` ; `mcp_exclude = True` retire un outil du serveur.

Les contributions sont les bienvenues : ouvrez une *issue* pour proposer un outil ou signaler un problème.

## 📜 Licence

Code d'OpenToolbox : [MIT](LICENSE) © 2026 Arthur Spinazzola.

Les versions téléchargées incluent des logiciels tiers sous leur propre licence, notamment
[FFmpeg](https://ffmpeg.org) (GPL v3, compilation [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds)),
[LibreOffice](https://www.libreoffice.org) (MPL 2.0), [7-Zip](https://www.7-zip.org) (LGPL, restriction unRAR),
[Tesseract](https://github.com/tesseract-ocr/tesseract) (Apache 2.0), [Qt / PySide6](https://www.qt.io/qt-for-python)
(LGPL v3), [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense), [PDFium](https://pdfium.googlesource.com/pdfium/)
et [pypdf](https://github.com/py-pdf/pypdf) (BSD), ainsi que des modèles d'IA (Whisper, Qwen2.5, Real-ESRGAN, LaMa,
DDColor…).

La liste complète (version exacte, licence, adresse des sources de chaque composant, bibliothèque Python et modèle)
et les textes de licence sont livrés avec l'application, dans le dossier **`THIRD_PARTY_LICENSES`** (sous macOS :
`OpenToolbox.app/Contents/Resources/THIRD_PARTY_LICENSES`).

