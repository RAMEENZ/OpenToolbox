# Journal des modifications

Chaque section `## X.Y.Z` sert telle quelle de notes de version sur GitHub (`packaging/release_notes.py`) :
écrivez pour l'utilisateur, pas pour le développeur. Les versions antérieures à 1.10.0 ne sont décrites que dans
l'historique Git.

## Non publié

## 1.12.1

- Le serveur MCP vérifie aussi la destination par défaut avant de créer des fichiers. Si vous avez choisi
  les dossiers accessibles, ajoutez le dossier des résultats ou demandez une destination autorisée.
- Les réglages de dossiers invalides sont signalés avant l’enregistrement. Une destination indisponible
  pendant un traitement par lots donne un message dans le journal.
- Fermer la fenêtre des composants ou des mises à jour pendant un téléchargement laisse le temps à la tâche
  de s’arrêter sans bloquer la fenêtre.
- Le renommage par lot protège les noms temporaires et les liens cassés. Le réassemblage vérifie la suite
  des morceaux à partir du fichier `.001` avant de créer le résultat.
- Les outils multimédias signalent les temps invalides. Une fin ou une durée de zéro n’est plus interprétée
  comme une demande de traiter tout le fichier.
- Sous Linux, réinstaller depuis les sources conserve l’exécutable de la version compilée. Le raccourci
  prend en charge les espaces dans le chemin du dossier personnel.

## 1.12.0

**Trouver un outil**
- **Recherche rapide (Ctrl+K ou Ctrl+P)**, depuis n'importe où : une fenêtre au centre, flèches pour choisir,
  Entrée pour ouvrir. Elle propose aussi les commandes des menus (Préférences, Composants…).
- La recherche classe les résultats par pertinence et tolère les fautes de frappe (« conpresser ») et les
  synonymes (« enlever le fond » trouve « Retirer l'arrière-plan »). Entrée ouvre le meilleur résultat.
- Accueil : une sélection **« Pour commencer »** de dix outils, jusqu'à ce que vous ayez vos propres favoris et
  outils récents. Pendant une recherche, une seule liste de résultats, classée.
- Ctrl+F filtre la liste de la barre latérale, comme avant.

**Tout en local, vérifié**
- Les 4 outils qui ont besoin d'Internet sont marqués 🌐 (accueil, barre latérale, page de l'outil) : les 247
  autres fonctionnent sans connexion.
- Chaque version est testée réseau coupé avant publication (`tests/offline_test.py`) : tous ces outils, avec
  les composants et modèles livrés, sans une seule tentative de connexion.

**Vérifier avant d'installer**
- Les empreintes SHA-256 des archives sont affichées sur la page de chaque version, avec les commandes pour les
  vérifier.
- README : nouvelle section « Vérifier le téléchargement » (empreinte, provenance GitHub, signature du projet
  avec OpenSSL et la clé publique).

**Connexion à une IA (MCP)**
- **« Voir ce que l'assistant reçoit »** (Aide › Connecter à une IA) : la liste exacte des outils appelables et de
  leurs paramètres, les instructions envoyées et les limites appliquées (dossiers, réseau, fichiers d'origine),
  avec vos réglages du moment. En ligne de commande : `OpenToolbox --mcp-preview`.

## 1.11.0

**Fiabilité**
- Journal des erreurs : une erreur inattendue est enregistrée (Aide › Journal des erreurs) au lieu de passer
  inaperçue dans la version installée ; une fenêtre la signale une fois.
- Déposer un très grand dossier (C:\, dossier personnel) ne fige plus la fenêtre : parcours limité à 50 000
  éléments ou 3 secondes, avec un avertissement ; les miniatures d'images se chargent ensuite, peu à peu.
- « Annuler » arrête aussi la séparation voix / musique et la préparation de podcast pendant leur analyse ;
  morceaux de plus de 30 minutes refusés par la séparation (mémoire).
- FFmpeg s'installe d'un bloc : une coupure pendant l'installation ne laisse plus d'exécutable tronqué, et deux
  outils lancés ensemble ne l'installent plus deux fois.
- Extraction 7z / RAR : refusée si le disque n'a pas la place pour le contenu décompressé.
- « Effacer les réglages mémorisés » remet aussi à zéro les outils déjà ouverts.

**Sécurité**
- Mises à jour : la signature couvre désormais le numéro de version (une ancienne archive ne peut plus être
  présentée comme une version plus récente).
- Connexion à une IA (MCP) : sans dossier choisi, l'assistant n'accède plus qu'aux dossiers Documents, Bureau,
  Téléchargements, Images, Vidéos, Musique et au dossier des résultats ; une case permet de lever la limite.
- Les programmes externes ne sont plus cherchés dans le dossier courant ; LibreOffice fourni avec l'application
  passe avant celui du système.

**Divers**
- Bouton « Version … disponible » traduit en anglais.

## 1.10.6

- Nouvel outil : événement de calendrier (.ics), à importer dans Google Agenda, Outlook ou Apple Calendrier
  (date, heure ou journée entière, lieu, description, rappel).

## 1.10.5

- Word n'est plus utilisé pour convertir un document qui charge des ressources extérieures (images liées,
  modèles distants) : LibreOffice, isolé du réseau, s'en charge.

## 1.10.4

- Recherches dans le texte bornées (plus de gel sur un motif pathologique), arrêts et archives plus robustes.

## 1.10.3

- 10 nouveaux outils (250 au total).
- Statistiques : nombres infinis et dépassements refusés proprement.

## 1.10.2

- Interface qui ne gèle plus pendant certaines opérations ; dossiers accessibles par une IA (MCP) mieux vérifiés.
- README en anglais.

## 1.10.1

- Interface en anglais : textes oubliés traduits, dates et nombres à l'anglaise.
