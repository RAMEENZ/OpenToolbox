# Sécurité

## Signaler une faille

Ne l'ouvrez pas en issue publique. Utilisez le signalement privé de GitHub :
[Security › Report a vulnerability](https://github.com/RAMEENZ/OpenToolbox/security/advisories/new).

Décrivez le problème, la version d'OpenToolbox, votre système et, si possible, les étapes ou un fichier pour le
reproduire. Vous recevrez une réponse dès que possible ; le correctif est publié avant la description de la faille.

## Ce qui compte comme une faille

- le serveur MCP qui lit ou écrit en dehors des dossiers autorisés, ou qui accède au réseau ;
- une mise à jour ou un composant téléchargé accepté sans signature ou empreinte valide ;
- un fichier d'entrée piégé (PDF, archive, image…) qui fait écrire en dehors du dossier de résultats ou exécuter du code ;
- une connexion réseau que l'utilisateur n'a pas demandée.

Seule la dernière version publiée est corrigée.

---

# Security (English)

Please do not open a public issue. Report privately through GitHub:
[Security › Report a vulnerability](https://github.com/RAMEENZ/OpenToolbox/security/advisories/new).
Include the OpenToolbox version, your OS and, if you can, steps or a file to reproduce it. Fixes are released before
the details are published. In scope: the MCP server escaping its allowed folders or reaching the network, an update or
component accepted without a valid signature or checksum, a crafted input file writing outside the output folder or
running code, and any network connection the user did not ask for. Only the latest release is fixed.
