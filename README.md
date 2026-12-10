# OpenToolbox

Boîte à outils de bureau pour **Linux** et **Windows** : **180 outils** pour les PDF, images, vidéos, audio,
documents, textes, fichiers et le quotidien. Tout est traité localement, et les résultats vont dans
`Téléchargements/OpenToolbox/<date> - <outil>/` (modifiable dans les préférences).

## Outils

| Catégorie | Outils |
|---|---|
| **PDF** (29) | fusionner, découper, extraire/réordonner, supprimer des pages, inverser, pivoter, compresser, protéger (AES-256), retirer le mot de passe, PDF ↔ images, extraire le texte, métadonnées (supprimer / modifier titre et auteur), informations, numéroter les pages, filigrane, OCR, plusieurs pages par feuille, livret à plier, uniformiser le format (A4…), signer avec une image, extraire les images, rogner les marges, pages blanches (supprimer / insérer), noir et blanc, aplatir, réparer, comparer deux versions |
| **Images** (23) | convertir (PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF, ICO ; HEIC en entrée), redimensionner, compresser, pivoter, supprimer l'EXIF/GPS, ajuster, informations, filigrane, collage, recadrer, icônes d'application, OCR, GIF/WebP animé, découper en grille, embellir une capture d'écran, SVG → PNG, filtres (sépia, vintage, dessin, bichromie…), fond uni → transparent, texte / mème / légende, comparer deux images, art ASCII, Base64, galerie web |
| **Vidéo et audio** (36) | convertir, compresser, couper, extraire l'audio, couper le son, remplacer la bande son, vidéo → GIF, redimensionner, pivoter/recadrer, vitesse, fusionner, extraire des images, sous-titres incrustés, planche contact, télécharger (yt-dlp), filigrane / logo, inverser, boucle, stabiliser, réduire le grain, fréquence d'images, fondus, musique de fond, diaporama photos → vidéo, convertir l'audio, nettoyer l'audio, fusionner l'audio, normaliser / amplifier le volume, fondu audio, tonalité, inverser, sonnerie (MP3/OGG/M4R iPhone), forme d'onde / spectrogramme, tags et pochette, découper aux silences, informations |
| **Documents** (10) | Office → PDF, conversions bureautiques, PDF → Word, Markdown → PDF/HTML, **factures et devis**, texte/HTML → PDF, CSV → Excel (.xlsx), extraire le texte (Word, PowerPoint, EPUB, HTML), décaler / convertir des sous-titres, publipostage (CSV + modèle → PDF) |
| **Texte et dév.** (44) | JSON, Base64, URL, liens de pistage, casse, nettoyage, lignes, compteur de mots, Unicode, hash, JWT, timestamps, mots de passe, UUID, Lorem ipsum, regex, diff, couleurs, QR code, CSV ↔ JSON/Markdown/XML, entités HTML, échappement (JSON, SQL, shell…), slug, morse, César/ROT13/Vigenère, chiffres romains, bases numériques, nombres en toutes lettres (chèques), YAML/TOML ↔ JSON, formateur SQL, extraction (e-mails, liens, téléphones, IBAN…), rechercher/remplacer, épeler (Anatole, Alpha…), texte stylé pour réseaux sociaux, chmod, sous-réseaux CIDR, codes HTTP, vérification IBAN/SIRET/carte/n° de sécu/TVA, chiffrer un message, cron, données de test fictives, tirage au sort, **codes-barres** |
| **Fichiers** (16) | renommage par lot, doublons, ZIP, extraction d'archives, ranger un dossier, espace disque, chiffrement (AES-256-GCM), découper/recoller, comparer deux dossiers, dossiers vides, exporter l'arborescence, identifier le vrai type d'un fichier, classer des photos par date (EXIF), réparer l'encodage (accents cassés), rechercher/remplacer dans des fichiers, fusionner des fichiers texte/CSV |
| **Système** (13) | rester éveillé, pixels morts / nettoyage du clavier, vitesse du disque, vitesse Internet, informations système, presse-papiers, synthèse vocale, outils réseau, gestionnaire de processus et ports ouverts, test des haut-parleurs / générateur de son, test du micro, test de la webcam, test du clavier |
| **Utilitaires** (9) | convertisseur d'unités, calculateur de dates, calculatrice, calculs du quotidien (TVA, pourcentages, addition, trajet, salaire brut ↔ net), simulateur de prêt et d'épargne, horloge mondiale, minuteur / chronomètre / Pomodoro, bloc-notes, ratio et résolution |

## Ergonomie

- **Accueil en cartes** avec recherche instantanée (Ctrl+K), **favoris** (★ ou Ctrl+D) et **outils récents**.
- **Déposez des fichiers n'importe où** dans la fenêtre : l'application propose les outils compatibles
  (ou les ajoute à l'outil ouvert). Fonctionne aussi avec « Ouvrir avec… » et Fichier › Ouvrir des fichiers.
- **Thème clair / sombre** (suit le système par défaut, menu Affichage).
- **Réglages mémorisés** pour chaque outil (sauf les mots de passe).
- **Résultats cliquables** en fin de traitement (double-clic pour ouvrir, clic droit pour afficher/copier le chemin),
  notification du bureau quand un long traitement se termine en arrière-plan.
- **Préférences** (Ctrl+,) : résultats dans un dossier daté ou **à côté des fichiers d'origine**, dossier des
  résultats, ouverture automatique du dossier à la fin.
- **Icône dans la zone de notification** : favoris, raccourcis, « Rester éveillé » en un clic ; option pour
  garder l'application en arrière-plan quand on ferme la fenêtre.

## Composants externes

L'application fonctionne sans eux, mais certains outils en ont besoin :

| Composant | Utilisé pour | Linux | Windows |
|---|---|---|---|
| FFmpeg | vidéo et audio | `sudo pacman -S ffmpeg` / `sudo apt install ffmpeg` | `winget install Gyan.FFmpeg`, ou `ffmpeg.exe` + `ffprobe.exe` dans `bin\` à côté de l'exe |
| LibreOffice | documents Office ↔ PDF | paquet `libreoffice` | `winget install TheDocumentFoundation.LibreOffice` |
| Ghostscript | meilleure compression PDF (facultatif) | paquet `ghostscript` | `winget install ArtifexSoftware.GhostScript` |
| Tesseract | OCR (facultatif) | `tesseract` + langue `tesseract-data-fra` / `tesseract-ocr-fra` | `winget install UB-Mannheim.TesseractOCR` |
| 7-Zip | archives 7Z/RAR (facultatif) | paquet `7zip` / `p7zip` | `winget install 7zip.7zip` |

L'état de ces composants est affiché sur la page d'accueil.

## Lancer depuis les sources

```bash
uv venv && uv pip install -e ".[heic]"      # ou : python -m venv .venv && .venv/bin/pip install -e ".[heic]"
.venv/bin/python -m opentoolbox
```

## Construire un exécutable

PyInstaller ne fait pas de compilation croisée : construisez chaque version **sur son système**.

- **Linux** : `./build_linux.sh` produit `dist/OpenToolbox/OpenToolbox` et une archive `.tar.gz`.
  `./install_linux.sh` l'installe dans `~/.local` avec une entrée dans le menu des applications
  (`./install_linux.sh --remove` pour désinstaller).
- **Windows** : `powershell -ExecutionPolicy Bypass -File build_windows.ps1 -WithFFmpeg` produit
  `dist\OpenToolbox\OpenToolbox.exe` et `dist\OpenToolbox-windows.zip`, avec FFmpeg intégré.
- **GitHub Actions** : `.github/workflows/build.yml` construit les deux versions à chaque tag `v*` et les publie dans une Release
  (ou à la demande).

## Ajouter un outil

Chaque outil est une classe enregistrée avec `@register` dans `opentoolbox/tools/*.py` :

- `BatchTool` : liste de fichiers + options déclaratives (`Opt`) + `process()`. La file d'attente, la progression,
  l'annulation et le dossier de sortie sont gérés automatiquement.
- `TransformTool` : texte en entrée, résultat mis à jour en direct (`transform()`).
- `GeneratorTool` : options puis `generate()`.
- `Tool` : page entièrement personnalisée (`create_widget()`).

## Licence

[MIT](LICENSE) © 2026 Arthur Spinazzola
