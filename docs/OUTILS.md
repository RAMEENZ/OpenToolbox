# Liste des outils

<!-- Fichier généré par packaging/tool_list.py depuis le code : ne pas modifier à la main. -->

OpenToolbox compte **251 outils**. La colonne MCP indique ceux qu'une IA peut appeler par le serveur MCP (outils sans page interactive ; « Aide › Connecter à une IA »). La colonne 🌐 indique ceux qui ont besoin d'Internet (4) ; tous les autres fonctionnent hors ligne, ce que vérifie `tests/offline_test.py`, réseau coupé.

## 📄 PDF (40)

| Outil | Identifiant | Description | MCP | 🌐 |
|---|---|---|---|---|
| Fusionner des PDF | `pdf-merge` | Assemble plusieurs PDF en un seul, dans l'ordre de la liste (glissez pour réordonner). | ✓ |  |
| Découper un PDF | `pdf-split` | Sépare un PDF en plusieurs fichiers : chaque page, toutes les N pages, ou selon des plages. | ✓ |  |
| Extraire / réordonner des pages | `pdf-extract` | Crée un nouveau PDF ne contenant que les pages choisies, dans l'ordre indiqué. | ✓ |  |
| Supprimer des pages | `pdf-delete` | Retire des pages d'un PDF. | ✓ |  |
| Inverser l'ordre des pages | `pdf-reverse` | Met la dernière page en premier (pratique après une numérisation recto/verso). | ✓ |  |
| Faire pivoter un PDF | `pdf-rotate` | Tourne toutes les pages ou seulement certaines. | ✓ |  |
| Compresser un PDF | `pdf-compress` | Réduit la taille d'un PDF en recompressant les images. Utilise Ghostscript s'il est installé (meilleur résultat), sinon un moteur intégré. | ✓ |  |
| Protéger par mot de passe | `pdf-protect` | Chiffre un PDF (AES-256) : le mot de passe sera demandé à l'ouverture. | ✓ |  |
| Retirer le mot de passe | `pdf-unlock` | Enregistre une copie non protégée d'un PDF dont vous connaissez le mot de passe. | ✓ |  |
| PDF en images | `pdf-to-images` | Convertit chaque page d'un PDF en image PNG ou JPEG. | ✓ |  |
| Images en PDF | `images-to-pdf` | Rassemble des images dans un PDF, une image par page, dans l'ordre de la liste. | ✓ |  |
| Extraire le texte d'un PDF | `pdf-text` | Enregistre le texte d'un PDF dans un fichier .txt (les PDF numérisés n'en contiennent pas). | ✓ |  |
| Supprimer les métadonnées d'un PDF | `pdf-metadata` | Retire l'auteur, le logiciel, les dates et les métadonnées XMP d'un PDF. | ✓ |  |
| Informations sur un PDF | `pdf-info` | Affiche le nombre de pages, le format, la protection et les métadonnées. | ✓ |  |
| Numéroter les pages | `pdf-numbers` | Ajoute les numéros de page (« 3 », « 3 / 12 », « Page 3 sur 12 »…) à la position de votre choix. | ✓ |  |
| Ajouter un filigrane (PDF) | `pdf-watermark` | Inscrit un texte (CONFIDENTIEL, COPIE, votre nom…) en transparence sur les pages d'un PDF. | ✓ |  |
| Plusieurs pages par feuille | `pdf-nup` | Regroupe 2, 4, 6, 8 ou 9 pages par feuille pour imprimer moins (diapositives, polycopiés). | ✓ |  |
| Créer un livret à plier | `pdf-booklet` | Réorganise les pages pour imprimer un livret : imprimez en recto verso (bord court), pliez au milieu, c'est dans l'ordre. | ✓ |  |
| Uniformiser le format des pages | `pdf-resize` | Met toutes les pages au même format (A4, Lettre…) en les réduisant ou agrandissant proportionnellement. | ✓ |  |
| Signer un PDF (image de signature) | `pdf-sign` | Appose l'image de votre signature (ou un tampon) sur une page, à l'endroit choisi. Astuce : photographiez votre signature sur fond blanc, le fond est retiré automatiquement. | ✓ |  |
| Extraire les images d'un PDF | `pdf-extract-images` | Récupère toutes les photos et illustrations contenues dans un PDF, dans leur qualité d'origine. | ✓ |  |
| Modifier titre et auteur d'un PDF | `pdf-edit-meta` | Change le titre, l'auteur, le sujet et les mots-clés affichés par les lecteurs PDF et les moteurs de recherche. | ✓ |  |
| Rogner les marges d'un PDF | `pdf-crop` | Supprime les marges blanches (détection automatique) ou rogne d'une valeur fixe : idéal pour lire sur liseuse. | ✓ |  |
| Pages blanches : supprimer ou insérer | `pdf-blank` | Retire les pages blanches d'un document numérisé, ou insère une page blanche après chaque page (prise de notes) ou à la fin (impression recto verso). | ✓ |  |
| Convertir un PDF en noir et blanc | `pdf-grayscale` | Passe tout le document en niveaux de gris, pour économiser l'encre couleur. Le texte reste sélectionnable. | ✓ |  |
| Aplatir un PDF (en images) | `pdf-flatten` | Transforme chaque page en image : formulaires, annotations et calques figés, texte non sélectionnable. Utile avant d'envoyer un document rempli ou caviardé. | ✓ |  |
| Réparer un PDF | `pdf-repair` | Tente de réparer un PDF abîmé ou qui s'ouvre mal en reconstruisant sa structure. | ✓ |  |
| Comparer deux PDF | `pdf-compare` | Repère les différences de texte entre deux versions d'un document (contrat, devis…), page par page. | ✓ |  |
| Rendre un PDF consultable (OCR) | `pdf-ocr` | Reconnaît le texte des PDF numérisés pour pouvoir le rechercher, le sélectionner et le copier (moteur intégré, aucune installation). | ✓ |  |
| Caviarder un PDF | `pdf-redact` | Masque définitivement des noms, IBAN, e-mails, téléphones, n° de sécurité sociale… sous des rectangles noirs. Le texte caché est réellement supprimé : les pages concernées sont converties en image. | ✓ |  |
| Tableaux PDF vers Excel | `pdf-to-excel` | Extrait les tableaux d'un PDF (relevés, factures, listes) vers un classeur Excel ou un CSV, en reconnaissant les colonnes et les nombres. PDF avec du texte (sinon, faites d'abord l'OCR). | ✓ |  |
| Découper selon les signets | `pdf-split-bookmarks` | Crée un PDF par chapitre en suivant les signets (table des matières) du document. | ✓ |  |
| Signets d'un PDF | `pdf-bookmarks` | Affiche, crée ou modifie la table des matières (signets) d'un PDF, et découpe le document par chapitre. |  |  |
| Remplir un formulaire PDF | `pdf-form` | Remplit les champs d'un formulaire PDF (Cerfa, dossiers d'inscription…), puis l'enregistre, figé ou non. Remplissage en série depuis un tableur CSV : un PDF par ligne. |  |  |
| Insérer un PDF dans un autre | `pdf-insert` | Insère un ou plusieurs PDF (annexe, page de garde, page oubliée…) à l'endroit voulu d'un document : le premier fichier de la liste est le document principal. | ✓ |  |
| En-têtes et pieds de page | `pdf-header-footer` | Ajoute un en-tête et un pied de page (gauche, centre, droite) : texte libre, numéro de page, date, nom du fichier. | ✓ |  |
| Annoter un PDF | `pdf-annotate` | Surligne des mots ou expressions, ajoute une note repliable ou appose un tampon (PAYÉ, COPIE, REÇU LE…), comme sur papier. | ✓ |  |
| Vérifier une signature électronique | `pdf-verify-signature` | Indique qui a signé un PDF, quand, si la signature est mathématiquement valide et si le document a été modifié depuis. | ✓ |  |
| Convertir en PDF/A (archivage) | `pdf-a` | Convertit un PDF au format d'archivage PDF/A-2b, demandé par les administrations, tribunaux et plateformes de dépôt : polices incluses, couleurs définies, rien d'actif. | ✓ |  |
| Scanner de documents (photos → PDF) | `doc-scanner` | Transforme des photos de documents prises au téléphone en un PDF net : feuille détectée et redressée, ombres retirées, fond blanc, texte consultable (OCR). | ✓ |  |

## 🖼️ Images (31)

| Outil | Identifiant | Description | MCP | 🌐 |
|---|---|---|---|---|
| Convertir des images | `img-convert` | Convertit vers PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF ou ICO (HEIC accepté en entrée). | ✓ |  |
| Redimensionner des images | `img-resize` | Change la taille des images en gardant leurs proportions. | ✓ |  |
| Compresser des images | `img-compress` | Réduit le poids des photos (JPEG/WebP) en limitant éventuellement leur taille. | ✓ |  |
| Pivoter / retourner des images | `img-rotate` | Tourne ou retourne les images (miroir). | ✓ |  |
| Supprimer les métadonnées d'images | `img-metadata` | Efface les données EXIF (position GPS, appareil, date…) avant de partager une photo. | ✓ |  |
| Ajuster des images | `img-adjust` | Noir et blanc, inversion des couleurs, contraste automatique ou ajout de bordure. | ✓ |  |
| Informations sur une image | `img-info` | Dimensions, format, profil de couleur et données EXIF (dont la position GPS). | ✓ |  |
| Filigrane sur des images | `img-watermark` | Ajoute un texte (© votre nom) ou votre logo sur des photos, en transparence. | ✓ |  |
| Assembler des images | `img-collage` | Combine plusieurs images en une seule : grille (mosaïque), bande horizontale ou colonne verticale. | ✓ |  |
| Recadrer des images | `img-crop` | Recadre au format voulu (carré, 4:5 Instagram, 16:9…) ou retire des marges, en gardant le sujet centré. | ✓ |  |
| Créer des icônes d'application | `img-icons` | À partir d'une image, génère favicon.ico, icône Windows (.ico), macOS (.icns) et PNG de 16 à 1024 px. | ✓ |  |
| Créer un GIF animé | `img-gif` | Assemble plusieurs images en GIF ou WebP animé (durée par image, boucle, taille). | ✓ |  |
| Découper une image en morceaux | `img-split` | Coupe une image en grille (carrousel Instagram, puzzle, impression en plusieurs feuilles). | ✓ |  |
| Embellir une capture d'écran | `img-beautify` | Ajoute un fond dégradé, des marges, des coins arrondis et une ombre : idéal pour présentations et réseaux. | ✓ |  |
| Convertir un SVG en image | `img-svg` | Rend des fichiers SVG (logos, icônes vectorielles) en PNG, JPEG ou WebP à la taille voulue. | ✓ |  |
| Filtres photo | `img-filters` | Sépia, vintage, flou, netteté, pixelisation, vignettage, dessin, posterisation, tons chauds ou froids… | ✓ |  |
| Rendre un fond uni transparent | `img-transparent` | Supprime un fond de couleur unie (blanc, vert…) autour d'un logo, d'une signature ou d'un objet → PNG. | ✓ |  |
| Ajouter du texte sur une image | `img-caption` | Écrit un texte en haut et/ou en bas (style mème), ou un bandeau de légende sous la photo. | ✓ |  |
| Comparer deux images | `img-compare` | Met en évidence les différences entre deux images (avant/après, versions d'une maquette) et les mesure. | ✓ |  |
| Image en art ASCII | `img-ascii` | Transforme une image en dessin fait de caractères (fichier texte et page HTML en couleur). | ✓ |  |
| Image en Base64 (data URI) | `img-base64` | Encode une image en data URI pour l'intégrer directement dans du HTML, du CSS ou un e-mail. | ✓ |  |
| Créer une galerie web | `img-gallery` | Fabrique une page HTML avec miniatures et visionneuse plein écran, à ouvrir ou mettre en ligne. | ✓ |  |
| Lire le texte d'une image (OCR) | `img-ocr` | Extrait le texte de photos, captures d'écran ou documents numérisés dans un fichier .txt. | ✓ |  |
| Photo d'identité | `id-photo` | Recadre une photo aux normes (carte d'identité, passeport, visa…) avec des repères pour la tête, puis crée une planche 10 × 15 cm à faire imprimer, ou une page A4. |  |  |
| Flouter ou masquer des zones | `img-blur` | Floute, pixelise ou noircit des zones d'une image : visages, plaques d'immatriculation, adresses ou informations personnelles sur une capture d'écran. |  |  |
| Retirer l'arrière-plan (IA) | `remove-bg` | Détoure automatiquement le sujet d'une photo (personne, objet, animal) : fond transparent, uni ou flouté façon « portrait ». Traitement local, sans envoi. | ✓ |  |
| Agrandir une image (IA) | `upscale` | Agrandit une image ×2 ou ×4 en recréant les détails (Real-ESRGAN) : vieilles photos, images trop petites, dessins. Plus net qu'un simple redimensionnement. | ✓ |  |
| Yeux rouges et horizon penché | `img-retouch` | Corrige automatiquement les yeux rouges du flash et redresse les photos penchées (horizon, bâtiments), en recadrant sans coins noirs. | ✓ |  |
| Kit favicon pour un site web | `favicon` | Crée toutes les icônes d'un site à partir d'un logo : favicon.ico, icônes Apple et Android, manifeste et le code HTML à coller. | ✓ |  |
| Coloriser une photo (IA) | `img-colorize` | Redonne des couleurs aux vieilles photos en noir et blanc, sur votre ordinateur (modèle DDColor téléchargé une fois, ≈ 210 Mo). | ✓ |  |
| Gomme magique (IA) | `img-erase` | Fait disparaître d'une photo un objet, une personne, un fil électrique ou un texte : peignez dessus, l'IA reconstitue le décor (hors ligne). |  |  |

## 🎬 Vidéo et audio (45)

| Outil | Identifiant | Description | MCP | 🌐 |
|---|---|---|---|---|
| Convertir des vidéos | `video-convert` | Convertit vers MP4, MKV, WebM, MOV ou AVI. | ✓ |  |
| Compresser des vidéos | `video-compress` | Réduit le poids d'une vidéo, avec une baisse de résolution possible. | ✓ |  |
| Couper une vidéo ou un audio | `media-trim` | Garde uniquement le passage entre un début et une fin. | ✓ |  |
| Extraire l'audio d'une vidéo | `video-extract-audio` | Récupère la bande son d'une vidéo en MP3, AAC, FLAC, WAV… | ✓ |  |
| Retirer le son d'une vidéo | `video-mute` | Supprime la piste audio sans réencoder l'image (instantané). | ✓ |  |
| Remplacer la bande son | `video-replace-audio` | Met un autre fichier audio sur une vidéo (musique, doublage…). | ✓ |  |
| Vidéo en GIF | `video-gif` | Transforme une vidéo (ou un passage) en GIF animé de bonne qualité. | ✓ |  |
| Redimensionner une vidéo | `video-resize` | Change la résolution d'une vidéo (1080p, 720p…). | ✓ |  |
| Pivoter / recadrer une vidéo | `video-rotate` | Tourne, retourne ou recadre une vidéo au format carré, vertical (9:16) ou 16:9. | ✓ |  |
| Changer la vitesse | `media-speed` | Accélère ou ralentit une vidéo ou un audio, sans changer la hauteur de la voix. | ✓ |  |
| Fusionner des vidéos | `video-merge` | Met des vidéos bout à bout dans l'ordre de la liste. La résolution de la première est utilisée. | ✓ |  |
| Extraire des images d'une vidéo | `video-frames` | Enregistre des images fixes à intervalle régulier, ou une seule image à un instant donné. | ✓ |  |
| Ajouter des sous-titres | `video-subtitles` | Incruste des sous-titres (SRT, ASS, VTT) dans l'image, ou les ajoute comme piste activable. | ✓ |  |
| Planche contact d'une vidéo | `video-contact-sheet` | Crée une image en mosaïque de vignettes réparties sur toute la vidéo, pour en voir le contenu d'un coup d'œil. | ✓ |  |
| Convertir de l'audio | `audio-convert` | Convertit entre MP3, AAC/M4A, Opus, Ogg, FLAC et WAV. | ✓ |  |
| Nettoyer l'audio | `audio-clean` | Réduit le bruit de fond, harmonise le volume et coupe les silences (audio ou vidéo). | ✓ |  |
| Fusionner des fichiers audio | `audio-merge` | Enchaîne plusieurs fichiers audio dans l'ordre de la liste. | ✓ |  |
| Informations multimédia | `media-info` | Durée, codecs, résolution, débit, pistes audio et sous-titres d'un fichier. | ✓ |  |
| Télécharger une vidéo | `video-download` | Télécharge des vidéos ou leur audio depuis YouTube, Vimeo, X, Instagram, TikTok et des centaines d'autres sites (yt-dlp). Respectez les droits d'auteur. |  | 🌐 télécharge les vidéos depuis Internet |
| Filigrane / logo sur une vidéo | `video-watermark` | Incruste votre logo ou un texte (© nom, @compte) dans un coin de la vidéo, en transparence. | ✓ |  |
| Inverser une vidéo (lecture à l'envers) | `video-reverse` | Lit la vidéo (et le son) à l'envers. Conseillé pour des clips courts : tout est chargé en mémoire. | ✓ |  |
| Répéter une vidéo en boucle | `video-loop` | Enchaîne la même vidéo plusieurs fois (boucle), ou jusqu'à atteindre une durée donnée. | ✓ |  |
| Stabiliser une vidéo | `video-stabilize` | Réduit les tremblements d'une vidéo filmée à la main (analyse en deux passes). | ✓ |  |
| Réduire le grain d'une vidéo | `video-denoise` | Atténue le bruit numérique (grain) des vidéos tournées en faible lumière. | ✓ |  |
| Changer la fréquence d'images | `video-fps` | Passe une vidéo à 24, 30 ou 60 images/s, avec option de fluidification (interpolation de mouvement). | ✓ |  |
| Fondu d'ouverture / de fermeture | `video-fade` | Ajoute un fondu au noir (et un fondu du son) au début et/ou à la fin d'une vidéo. | ✓ |  |
| Ajouter une musique de fond | `video-music` | Mélange une musique à la vidéo en gardant le son d'origine (voix), avec un volume réglable. | ✓ |  |
| Diaporama vidéo (photos → vidéo) | `video-slideshow` | Transforme une série de photos en vidéo MP4, avec durée par photo, fondus et musique facultative. | ✓ |  |
| Volume : normaliser ou amplifier | `audio-volume` | Harmonise le volume (norme de diffusion EBU R128 : podcasts, YouTube) ou augmente / baisse le son d'un audio ou d'une vidéo. | ✓ |  |
| Fondu audio (entrée / sortie) | `audio-fade` | Fait monter progressivement le son au début et/ou le fait descendre à la fin. | ✓ |  |
| Changer la tonalité | `audio-pitch` | Monte ou descend la hauteur du son (en demi-tons) sans changer la vitesse : transposer un morceau. | ✓ |  |
| Inverser un audio | `audio-reverse` | Lit un fichier audio à l'envers. | ✓ |  |
| Créer une sonnerie | `ringtone` | Extrait un passage d'une musique avec fondus, au format sonnerie Android (MP3/OGG) ou iPhone (M4R). | ✓ |  |
| Image de forme d'onde / spectrogramme | `audio-waveform` | Dessine la forme d'onde ou le spectrogramme d'un son dans une image PNG. | ✓ |  |
| Modifier les tags d'une musique | `audio-tags` | Titre, artiste, album, année, genre, n° de piste et pochette, sans réencoder le son. | ✓ |  |
| Découper aux silences | `audio-split-silence` | Sépare un enregistrement en plusieurs pistes à chaque silence (vinyle numérisé, dictée, album entier). | ✓ |  |
| Enregistreur d'écran | `screen-record` | Filme l'écran ou une fenêtre, avec ou sans micro, en MP4 : tutoriels, démonstrations, bugs à montrer. Pause, compte à rebours. |  |  |
| Dictaphone | `dictaphone` | Enregistre le micro (notes vocales, réunions, cours) en M4A, MP3 ou WAV, avec pause et liste des enregistrements. |  |  |
| Timelapse (accéléré) | `video-timelapse` | Accélère fortement une vidéo (×4 à ×1000) pour en faire un timelapse fluide, sans le son. | ✓ |  |
| Transcrire l'audio (IA) | `transcribe` | Transforme la parole d'un fichier audio ou vidéo en texte ou en sous-titres (SRT, VTT) avec Whisper, dans 99 langues, sans rien envoyer sur Internet. | ✓ |  |
| Séparer la voix et la musique (IA) | `audio-separate` | Isole la voix d'une chanson ou d'un enregistrement (karaoké, remix, interview dans un lieu bruyant) et/ou la musique seule, sur votre ordinateur. | ✓ | 🌐 télécharge son modèle d'IA (non redistribuable) au premier usage |
| Sous-titres automatiques (IA) | `video-auto-subtitles` | Transcrit la parole d'une vidéo, la traduit si besoin, puis ajoute les sous-titres : incrustés dans l'image ou en piste activable. Tout se fait hors ligne. | ✓ |  |
| Chapitres automatiques (changements de scène) | `video-chapters` | Repère les changements de scène d'une vidéo et crée des chapitres : intégrés à la vidéo (navigation dans le lecteur) et en liste prête pour YouTube. | ✓ |  |
| Préparer un épisode de podcast | `audio-podcast` | Met un enregistrement aux normes des plateformes de podcast : volume normalisé (−16 LUFS), MP3 léger, titre, auteur, numéro d'épisode et pochette. | ✓ |  |
| Compresser une vidéo pour une taille donnée | `video-target-size` | Réduit une vidéo pour qu'elle tienne sous une taille précise (8 Mo, 25 Mo pour un e-mail ou Discord…) : débit calculé, encodage en deux passes, résolution adaptée. | ✓ |  |

## 📝 Documents (17)

| Outil | Identifiant | Description | MCP | 🌐 |
|---|---|---|---|---|
| Documents Office en PDF | `doc-to-pdf` | Convertit Word, Excel, PowerPoint, OpenDocument, RTF… en PDF. Word, Excel, CSV, texte et Markdown sont convertis sans rien installer ; les autres formats utilisent LibreOffice. | ✓ |  |
| Convertir des documents | `doc-convert` | Convertit entre formats bureautiques : DOCX, ODT, RTF, TXT, HTML, XLSX, ODS, CSV, PPTX, ODP (LibreOffice). | ✓ |  |
| PDF en Word | `pdf-to-word` | Transforme un PDF en document Word modifiable (texte et images). Avec LibreOffice, la mise en page est mieux conservée et l'ODT est disponible. | ✓ |  |
| Markdown en PDF / HTML | `md-to-pdf` | Met en page des fichiers Markdown (.md) en PDF ou en page HTML autonome. | ✓ |  |
| Créer une facture ou un devis | `invoice` | Remplissez vos coordonnées, le client et les lignes : OpenToolbox produit un PDF propre avec totaux HT, TVA et TTC. |  |  |
| Texte ou page HTML en PDF | `text-to-pdf` | Met en page des fichiers .txt (code, notes, logs) ou .html simples en PDF, avec numéros de ligne en option. | ✓ |  |
| CSV en classeur Excel | `csv-to-xlsx` | Convertit des CSV en .xlsx (séparateur et accents détectés) ; plusieurs CSV peuvent devenir les feuilles d'un seul classeur. | ✓ |  |
| Extraire le texte de documents | `doc-to-text` | Récupère le texte brut de fichiers Word, OpenDocument, PowerPoint, EPUB, RTF ou HTML (via LibreOffice pour les formats Office). | ✓ |  |
| Décaler / convertir des sous-titres | `subtitles-edit` | Resynchronise des sous-titres en avance ou en retard, change la vitesse (23,976 ↔ 25 i/s) et convertit SRT ↔ VTT ↔ texte. | ✓ |  |
| Publipostage (documents personnalisés) | `mail-merge` | Génère un document par ligne d'un tableau CSV à partir d'un modèle texte, HTML ou Markdown contenant des champs {{nom}}, {{adresse}}… : attestations, courriers, badges, diplômes. | ✓ |  |
| Créer un livre numérique (EPUB) | `epub` | Assemble des fichiers Markdown, texte ou HTML en un livre EPUB lisible sur liseuse, tablette ou téléphone, avec table des matières et couverture. | ✓ |  |
| Traduire des fichiers (IA) | `translate-files` | Traduit des textes, des notes Markdown et des sous-titres (SRT, VTT) entre le français, l'anglais, l'espagnol, l'allemand, l'italien, le portugais et le néerlandais, hors ligne. | ✓ |  |
| Facture électronique Factur-X | `facturx` | Crée une facture conforme à la facturation électronique (Factur-X, profil EN 16931) : PDF lisible + données structurées intégrées, vérifiées par le schéma officiel. |  |  |
| Comparer deux documents | `doc-compare` | Compare deux versions d'un document (Word, OpenDocument, PDF, texte) et produit un rapport : passages ajoutés, supprimés et modifiés mot à mot. | ✓ |  |
| Tableur en PDF imprimable | `sheet-to-pdf` | Transforme un classeur Excel ou un CSV en PDF bien imprimé : chaque feuille tient dans la largeur de la page, la ligne d'en-tête est répétée, l'orientation est choisie seule. | ✓ |  |
| Page web enregistrée en PDF ou EPUB | `web-to-pdf` | Transforme une page web enregistrée (HTML ou MHTML « fichier unique ») en PDF ou en livre EPUB propre, sans menus ni publicités, pour la lire ou l'archiver. | ✓ |  |
| Résumer un document (IA) | `ai-summarize` | Résume un document, un PDF, un compte rendu ou une transcription, en paragraphes ou en points clés, sur votre ordinateur (modèle Qwen2.5, hors ligne). | ✓ |  |

## ⌨️ Texte et développement (48)

| Outil | Identifiant | Description | MCP | 🌐 |
|---|---|---|---|---|
| Formateur JSON | `json` | Valide, indente, minifie ou trie un JSON. Les erreurs indiquent la ligne et la colonne. | ✓ |  |
| Base64 | `base64` | Encode ou décode du texte en Base64 (standard ou compatible URL). | ✓ |  |
| Encodeur et analyseur d'URL | `url` | Encode/décode les caractères spéciaux d'une URL, ou détaille ses composants et paramètres. | ✓ |  |
| Nettoyer des liens | `clean-links` | Retire les paramètres de pistage (utm_*, fbclid, gclid…) de tous les liens d'un texte. | ✓ |  |
| Changer la casse | `case` | MAJUSCULES, minuscules, Titre, Phrase, camelCase, snake_case, kebab-case… | ✓ |  |
| Nettoyer du texte | `clean-text` | Supprime les caractères invisibles, espaces superflus, sauts de ligne et guillemets typographiques. | ✓ |  |
| Trier et dédoublonner des lignes | `lines` | Trie, inverse, mélange, numérote ou supprime les doublons et lignes vides d'une liste. | ✓ |  |
| Compteur de mots | `word-count` | Mots, caractères, phrases, paragraphes, temps de lecture et mots les plus fréquents. | ✓ |  |
| Inspecteur Unicode | `unicode` | Affiche chaque caractère avec son code, son nom et sa catégorie. Signale les caractères invisibles. | ✓ |  |
| Empreintes de texte (hash) | `hash-text` | Calcule MD5, SHA-1, SHA-256, SHA-512, SHA-3 et BLAKE2 d'un texte. Pour des fichiers, voir « Empreintes de fichiers ». | ✓ |  |
| Décodeur JWT | `jwt` | Affiche l'en-tête et le contenu d'un jeton JWT, avec ses dates d'émission et d'expiration. (La signature n'est pas vérifiée.) | ✓ |  |
| Convertisseur de dates (timestamp) | `timestamp` | Convertit un timestamp Unix (s, ms, µs) ou une date en tous les formats courants. Vide = maintenant. | ✓ |  |
| Générateur de mots de passe | `password` | Crée des mots de passe aléatoires robustes (générateur cryptographique). | ✓ |  |
| Générateur d'UUID | `uuid` | Génère des UUID v4 (aléatoires), v7 (triables par date) ou v1. | ✓ |  |
| Texte de remplissage (Lorem ipsum) | `lorem` | Génère du faux texte pour des maquettes. | ✓ |  |
| Convertir des données (CSV, JSON, XML) | `data-convert` | CSV ↔ JSON, CSV ou JSON → tableau Markdown, et mise en forme de XML. Le séparateur est détecté. | ✓ |  |
| Entités HTML | `html-entities` | Encode (&lt; &eacute; &#233;…) ou décode les entités HTML. | ✓ |  |
| Échapper une chaîne | `escape` | Échappe ou déséchappe du texte pour JSON, JavaScript, Python, regex, shell, SQL, CSV ou XML. | ✓ |  |
| Créer un slug d'URL | `slug` | Transforme un titre en adresse web propre : « Été 2026 : nos idées ! » → ete-2026-nos-idees. | ✓ |  |
| Code Morse | `morse` | Traduit du texte en morse (· —) et inversement. Le sens est détecté automatiquement. | ✓ |  |
| Chiffres classiques (César, ROT13, Vigenère) | `cipher` | Codes secrets classiques : ROT13, César (décalage), Vigenère (clé), Atbash, Rail Fence (zigzag). Pour jouer ou les énigmes. | ✓ |  |
| Chiffres romains | `roman` | Convertit des nombres en chiffres romains (2026 → MMXXVI) et inversement, une valeur par ligne. | ✓ |  |
| Bases numériques (binaire, hexa…) | `bases` | Convertit un nombre entre décimal, hexadécimal, binaire, octal et base 36 ; ou du texte en binaire/hexa. | ✓ |  |
| Nombre en toutes lettres | `number-words` | Écrit un nombre ou un montant en lettres (chèques, factures, contrats) : 1 280,50 € → mille deux cent quatre-vingts euros… | ✓ |  |
| YAML / TOML ↔ JSON | `yaml-json` | Convertit YAML → JSON, JSON → YAML et TOML → JSON. Pratique pour Docker Compose, Kubernetes, CI… | ✓ |  |
| Formateur SQL | `sql` | Met en forme une requête SQL sur plusieurs lignes, mots-clés en majuscules ; ou la compacte sur une ligne. | ✓ |  |
| Extraire e-mails, liens, téléphones… | `extract` | Retrouve dans un texte toutes les adresses e-mail, URL, numéros de téléphone, IP, dates, hashtags… | ✓ |  |
| Rechercher et remplacer | `find-replace` | Remplace un mot ou un motif dans tout un texte, avec ou sans expressions régulières. | ✓ |  |
| Épeler (alphabet radio) | `spell` | Épelle un nom, une référence ou un code au téléphone : A comme Anatole, ou Alpha Bravo Charlie (OTAN). | ✓ |  |
| Texte stylé (réseaux sociaux) | `fancy-text` | 𝐆𝐫𝐚𝐬, 𝘪𝘵𝘢𝘭𝘪𝘲𝘶𝘦, 𝓬𝓪𝓵𝓵𝓲𝓰𝓻𝓪𝓹𝓱𝓲𝓮, 𝕕𝕠𝕦𝕓𝕝𝕖, b̶a̶r̶r̶é̶, ʇuǝʌuᴉ… à coller dans une bio Instagram, LinkedIn, un pseudo. | ✓ |  |
| Calculateur de permissions (chmod) | `chmod` | Traduit des permissions Unix : 755 ↔ rwxr-xr-x, avec l'explication pour le propriétaire, le groupe et les autres. | ✓ |  |
| Calculateur de sous-réseau (CIDR) | `subnet` | Plage d'adresses, masque, passerelle, broadcast et nombre d'hôtes d'un réseau : 192.168.1.0/24, IPv4 ou IPv6. | ✓ |  |
| Codes HTTP | `http-codes` | Signification des codes de réponse HTTP (404, 503…). Laissez vide pour voir la liste complète. | ✓ |  |
| Vérifier IBAN, SIRET, carte, n° de sécu | `validate` | Contrôle la validité (clé de contrôle) d'un IBAN, SIREN/SIRET, numéro de carte, n° de sécurité sociale, EAN, TVA. | ✓ |  |
| Chiffrer un message | `encrypt-text` | Chiffre un texte avec un mot de passe (AES-256-GCM) pour l'envoyer en toute discrétion. Le destinataire le déchiffre ici avec le même mot de passe. | ✓ |  |
| Expliquer une expression cron | `cron` | Traduit une planification cron (« */15 9-18 * * 1-5 ») en français et liste les prochaines exécutions. | ✓ |  |
| Données de test fictives | `fake-data` | Génère des personnes fictives (nom, e-mail, téléphone, adresse, date de naissance…) en CSV, JSON ou SQL. | ✓ |  |
| Tirage au sort et hasard | `random` | Tire au sort des gagnants, mélange une liste, fait des équipes, lance des dés, pile ou face, nombre aléatoire. | ✓ |  |
| Générateur de codes-barres | `barcode` | Crée des codes-barres EAN-13, UPC, ISBN, Code 128, Code 39… en PNG ou SVG ; la clé de contrôle est calculée. |  |  |
| Testeur d'expressions régulières | `regex` | Teste une expression régulière (syntaxe Python) : correspondances surlignées, groupes, remplacement. |  |  |
| Comparer deux textes | `diff` | Met en évidence les lignes ajoutées, supprimées ou modifiées entre deux versions d'un texte. |  |  |
| Couleurs et contraste | `color` | Convertit une couleur (HEX, RGB, HSL, OKLCH…), la prélève à l'écran, vérifie le contraste WCAG et extrait la palette d'une image. |  |  |
| Générateur de QR code | `qrcode` | Crée un QR code pour un lien, un texte, un accès Wi-Fi ou une carte de contact. Export PNG ou SVG. |  |  |
| Empreintes de fichiers (checksum) | `hash-files` | Calcule SHA-256, MD5… d'un fichier téléchargé et compare-la à l'empreinte attendue. | ✓ |  |
| Traduire un texte (IA) | `translate` | Traduit un texte entre 7 langues européennes, entièrement hors ligne : rien n'est envoyé sur Internet. |  |  |
| Punycode (domaines accentués) | `punycode` | Convertit un nom de domaine accentué ou non latin en Punycode (café.fr → xn--caf-dma.fr) et inversement, une valeur par ligne. Les adresses web complètes sont acceptées. | ✓ |  |
| Fichier .htpasswd et en-tête Basic Auth | `htpasswd` | Crée la ligne à ajouter dans un fichier .htpasswd (Apache, nginx) et l'en-tête HTTP « Authorization: Basic » d'un identifiant et d'un mot de passe. | ✓ |  |
| Carte de visite (vCard) | `vcard` | Crée une fiche contact vCard (.vcf) à importer dans un carnet d'adresses ou à mettre dans un QR code (outil « Générateur de QR code »). | ✓ |  |

## 🗂️ Fichiers (19)

| Outil | Identifiant | Description | MCP | 🌐 |
|---|---|---|---|---|
| Renommer des fichiers par lot | `rename` | Renomme de nombreux fichiers d'un coup : modèle avec numérotation et date, rechercher/remplacer (regex possible), casse. Aperçu avant de valider, et annulation possible. |  |  |
| Trouver les doublons | `duplicates` | Repère les fichiers identiques (même contenu, quel que soit le nom) et libère de la place. |  |  |
| Créer une archive ZIP | `zip` | Compresse des fichiers et des dossiers dans un fichier ZIP. | ✓ |  |
| Extraire des archives | `unzip` | Décompresse ZIP, 7Z, RAR, TAR, GZ, BZ2, XZ…, chacune dans son propre dossier. | ✓ |  |
| Ranger un dossier | `organize` | Trie les fichiers d'un dossier (Téléchargements, Bureau…) dans des sous-dossiers par type, date ou extension. |  |  |
| Analyser l'espace disque | `storage` | Montre quels dossiers et quels fichiers prennent le plus de place. |  |  |
| Chiffrer / déchiffrer des fichiers | `encrypt` | Protège n'importe quel fichier par mot de passe (AES-256). Sans le mot de passe, son contenu est illisible. Les fichiers chiffrés portent l'extension .otbx. | ✓ |  |
| Découper / recoller un gros fichier | `split-file` | Coupe un fichier trop gros (pour un e-mail, une clé FAT32…) en morceaux .001, .002…, puis les rassemble à l'identique. | ✓ |  |
| Comparer deux dossiers | `folder-compare` | Liste les fichiers présents d'un seul côté ou différents entre deux dossiers (sauvegarde, clé USB…), et peut copier les manquants. | ✓ |  |
| Supprimer les dossiers vides | `empty-folders` | Trouve les dossiers vides (ou ne contenant que des fichiers système comme .DS_Store, Thumbs.db) et les met à la corbeille. | ✓ |  |
| Exporter la liste d'un dossier | `folder-tree` | Crée l'arborescence d'un dossier en texte (tree) ou un inventaire CSV/Excel avec tailles et dates. | ✓ |  |
| Identifier le vrai type d'un fichier | `file-type` | Lit la signature interne des fichiers pour reconnaître leur vrai format, même sans extension ou avec une mauvaise extension, et peut la corriger. | ✓ |  |
| Classer des photos par date | `photos-by-date` | Renomme photos et vidéos d'après leur date de prise de vue (EXIF) et/ou les range par année et mois. | ✓ |  |
| Convertir l'encodage de fichiers texte | `text-encoding` | Répare les accents cassés (Ã©, �) en convertissant en UTF-8, et uniformise les fins de ligne (Windows / Linux). | ✓ |  |
| Rechercher / remplacer dans des fichiers | `replace-in-files` | Remplace un texte dans de nombreux fichiers d'un coup (code, sous-titres, CSV, configurations…). | ✓ |  |
| Fusionner des fichiers texte / CSV | `merge-text` | Assemble plusieurs fichiers texte, CSV ou logs en un seul. Pour les CSV, l'en-tête n'est gardé qu'une fois. | ✓ |  |
| Effacement sécurisé | `secure-delete` | Supprime définitivement des fichiers en écrasant leur contenu avant suppression (sans passer par la corbeille). Efficace sur disque dur et clé USB ; sur un SSD, préférez le chiffrement du disque. |  |  |
| Tester une clé USB ou carte SD | `usb-check` | Détecte les clés et cartes mémoire contrefaites (« 2 To » qui n'en font que 32) et les zones défectueuses : écrit puis relit l'espace libre, sans toucher aux fichiers présents. |  |  |
| Chaîne d'actions | `workflow` | Enchaîne plusieurs outils sur les mêmes fichiers en une fois (ex. redimensionner → filigrane → compresser) et mémorise vos chaînes pour les réutiliser. |  |  |

## 🖥️ Système (18)

| Outil | Identifiant | Description | MCP | 🌐 |
|---|---|---|---|---|
| Rester éveillé | `keep-awake` | Empêche l'ordinateur de se mettre en veille (et l'écran de s'éteindre) pendant une durée choisie. |  |  |
| Pixels morts et nettoyage du clavier | `screen-tests` | Affiche des couleurs unies en plein écran pour repérer les pixels morts, ou bloque le clavier le temps de le nettoyer. |  |  |
| Test de vitesse du disque | `disk-speed` | Mesure la vitesse d'écriture et de lecture séquentielles d'un disque, d'une clé USB ou d'une carte SD. |  |  |
| Test de vitesse Internet | `net-speed` | Mesure la latence, le débit descendant et montant (serveurs speed.cloudflare.com). |  | 🌐 mesure le débit de la connexion Internet |
| Informations système et batterie | `system-info` | Résumé de la machine (processeur, mémoire, disques, écrans) et santé de la batterie. |  |  |
| Historique du presse-papiers | `clipboard` | Garde les derniers textes copiés pour les retrouver et les recoller. L'historique reste en mémoire et disparaît à la fermeture. |  |  |
| Lire un texte à voix haute | `tts` | Fait lire un texte par les voix installées sur l'ordinateur. |  |  |
| Gestionnaire de processus | `processes` | Programmes qui consomment le plus de processeur ou de mémoire, fermeture forcée, et ports réseau ouverts. |  |  |
| Test des haut-parleurs et générateur de son | `speaker-test` | Vérifie les canaux gauche / droit, joue une fréquence précise, un balayage grave → aigu ou un bruit blanc. |  |  |
| Test du microphone | `mic-test` | Affiche le niveau du micro en direct et permet de s'enregistrer quelques secondes pour se réécouter. |  |  |
| Test de la webcam | `webcam` | Affiche l'image de votre caméra pour vérifier cadrage et lumière avant une visio, et prend des photos. |  |  |
| Test du clavier | `keyboard-test` | Affiche chaque touche pressée (nom, code, modificateurs) pour repérer une touche défectueuse ou identifier un raccourci. |  |  |
| Outils réseau | `network` | Adresses IP (locale et publique), résolution DNS, test d'un port, ping et vérification d'un site web. |  | 🌐 interroge des serveurs (ping, DNS, ports, sites web) |
| Programmes au démarrage | `startup` | Liste les programmes lancés à l'ouverture de session, les active ou désactive en un clic, en ajoute ou en retire : démarrage plus rapide. |  |  |
| Nettoyer les fichiers temporaires | `temp-cleaner` | Libère de la place en supprimant fichiers temporaires, caches des navigateurs, miniatures et rapports d'erreurs, après vous avoir montré ce qui sera effacé. |  |  |
| Logiciels installés | `installed-apps` | Liste les logiciels installés avec version, éditeur, date et taille ; exportez la liste ou lancez la désinstallation d'un logiciel. |  |  |
| Santé des disques (SMART) | `disk-health` | Indique si vos disques durs et SSD sont en bon état : alertes SMART, usure, température, heures de fonctionnement et erreurs, pour anticiper une panne. |  |  |
| Mots de passe Wi-Fi enregistrés | `wifi-passwords` | Retrouve le mot de passe des réseaux Wi-Fi déjà enregistrés sur cet ordinateur, et le partage par QR code à scanner avec un téléphone. |  |  |

## 🧰 Utilitaires (33)

| Outil | Identifiant | Description | MCP | 🌐 |
|---|---|---|---|---|
| Convertisseur d'unités | `units` | Longueurs, masses, températures, volumes, vitesses, données (Mo/Mio), énergie, pression, angles… |  |  |
| Calculateur de dates | `dates` | Écart entre deux dates (jours, semaines, jours ouvrés hors fériés français), ajout ou retrait de jours, âge exact. |  |  |
| Calculatrice | `calculator` | Une ligne = un calcul. Fonctions (sqrt, sin, log…), pourcentages, variables (« tva = 20 % ») et « ans » pour le résultat précédent. | ✓ |  |
| Calculs du quotidien | `everyday-calc` | TVA (HT ↔ TTC), pourcentages et évolutions, remises, partage d'addition et pourboire, coût d'un trajet, salaire brut ↔ net. |  |  |
| Simulateur de prêt et d'épargne | `loan` | Mensualités, coût total et tableau d'amortissement d'un emprunt ; capital final d'une épargne avec intérêts composés. |  |  |
| Horloge mondiale et fuseaux horaires | `timezones` | Quelle heure est-il à Tokyo ? Convertit une heure d'un fuseau à l'autre pour caler une réunion internationale. |  |  |
| Minuteur, chronomètre et Pomodoro | `timer` | Compte à rebours avec alerte, chronomètre avec tours, et sessions Pomodoro (25 min de travail / 5 min de pause). |  |  |
| Bloc-notes | `notes` | Plusieurs notes rapides enregistrées automatiquement, retrouvées à chaque ouverture de l'application. |  |  |
| Calculateur de ratio et de résolution | `aspect-ratio` | Calcule le format (16:9, 4:3…) d'une taille, la dimension manquante pour garder les proportions, et la densité (PPP) d'un écran. |  |  |
| Simulateur d'impôt sur le revenu | `income-tax` | Estime l'impôt 2026 (revenus 2025) : quotient familial et son plafonnement, décote, taux marginal et taux moyen, à partir des salaires, retraites et autres revenus. | ✓ |  |
| Frais kilométriques (barème fiscal) | `mileage` | Calcule les frais réels de trajet selon le barème kilométrique officiel (voiture, moto, cyclomoteur, majoration électrique), à partir d'une distance annuelle ou d'un trajet quotidien. | ✓ |  |
| Congés payés : jours acquis et indemnité | `paid-leave` | Jours de congés acquis (2,5 jours ouvrables par mois) et indemnité de congés : comparaison de la règle du dixième et du maintien de salaire, la plus favorable s'applique. | ✓ |  |
| Indemnité de licenciement / rupture conventionnelle | `severance` | Indemnité légale minimale de licenciement ou de rupture conventionnelle : 1/4 de mois par année d'ancienneté jusqu'à 10 ans, 1/3 au-delà, avec le salaire de référence le plus favorable. | ✓ |  |
| Révision de loyer (IRL) | `rent-review` | Calcule le loyer révisé selon l'indice de référence des loyers (IRL) publié chaque trimestre par l'Insee : loyer × nouvel indice ÷ ancien indice. | ✓ |  |
| IMC et besoins caloriques | `bmi` | Indice de masse corporelle, fourchette de poids de référence, métabolisme de base et besoins caloriques journaliers. | ✓ |  |
| Recette : ajuster les quantités | `recipe` | Recalcule les quantités d'une liste d'ingrédients pour un autre nombre de personnes (fractions comprises). | ✓ |  |
| Simulateur d'allocation chômage (ARE) | `unemployment` | Estime l'allocation chômage journalière et mensuelle, sa durée et la dégressivité, à partir de votre salaire et de vos mois travaillés. | ✓ |  |
| Estimer sa retraite | `retirement` | Estime la pension du régime général et de l'Agirc-Arrco selon l'âge de départ : âge légal, trimestres requis, décote ou surcote, points de complémentaire. | ✓ |  |
| Simulateur de prime d'activité | `activity-bonus` | Estime la prime d'activité versée par la CAF (barème d'avril 2026) selon vos revenus du travail, votre foyer et vos autres ressources. | ✓ |  |
| Coût d'un salarié et salaire net | `employee-cost` | Pour un salaire brut, estime le salaire net, les cotisations patronales (réduction générale 2026 comprise) et le coût total pour l'employeur. | ✓ |  |
| Micro-entreprise ou SASU ? | `micro-vs-sasu` | Compare ce qui vous reste en poche en micro-entreprise et en SASU (salaire ou dividendes) pour un même chiffre d'affaires, après cotisations et impôts. | ✓ |  |
| Plus-value immobilière | `property-capital-gain` | Calcule l'impôt sur la plus-value à la vente d'un bien immobilier (hors résidence principale) : abattements selon la durée de détention, forfaits de frais et de travaux, surtaxe. | ✓ |  |
| Frais de notaire | `notary-fees` | Estime les « frais de notaire » d'un achat immobilier, ancien ou neuf : droits de mutation selon le département, émoluments du notaire, contribution de sécurité immobilière, débours. | ✓ |  |
| Partage de dépenses entre amis | `split-expenses` | Vacances, colocation, cadeau commun : notez qui a payé quoi, OpenToolbox calcule qui doit combien à qui, avec le moins de virements possible. | ✓ |  |
| Coût d'un trajet en voiture | `trip-cost` | Calcule le coût d'un trajet en voiture thermique ou électrique : carburant ou recharge, péages, et le prix par passager pour un covoiturage. | ✓ |  |
| Arithmétique : PGCD, nombres premiers, équations | `arithmetic` | PGCD et PPCM, décomposition en facteurs premiers, combinaisons et arrangements, résolution d'une équation du second degré (racines réelles ou complexes). | ✓ |  |
| Statistiques d'une série | `stats` | Moyenne, médiane, mode, quartiles, écart-type et étendue d'une liste de nombres (notes, mesures, dépenses…), à coller depuis un tableur. | ✓ |  |
| Code couleur des résistances | `resistor` | Trouve la valeur d'une résistance à partir de ses anneaux de couleur (4 ou 5 anneaux), ou les couleurs d'une valeur. | ✓ |  |
| Petits calculs de physique | `physics` | Loi d'Ohm et puissance, distance d'un orage (délai entre éclair et tonnerre), chute libre, décroissance radioactive (demi-vie). | ✓ |  |
| Lever et coucher du soleil, phase de la Lune | `sun-moon` | Heures de lever et de coucher du soleil, aube et crépuscule, durée du jour, et phase de la Lune pour un lieu et une date. Heures données à l'heure de cet ordinateur. | ✓ |  |
| Compter ses heures (pointage) | `timesheet` | Additionne les heures travaillées à partir des horaires de pointage (une ligne par jour, plusieurs plages possibles) et les compare à la durée prévue : heures supplémentaires ou manquantes. | ✓ |  |
| Voiture électrique : recharge et coût | `ev-cost` | Temps et coût d'une recharge selon la batterie et la borne, et comparaison du coût au kilomètre avec une voiture essence ou diesel. | ✓ |  |
| Événement de calendrier (.ics) | `ics-event` | Crée un fichier d'événement .ics à ouvrir ou à envoyer pour l'ajouter à Google Agenda, Outlook ou Apple Calendrier. | ✓ |  |

