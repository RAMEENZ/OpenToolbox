#!/bin/sh
# Signe les fichiers d'une version publiée (GitHub Actions, tâche « release ») : pour chaque fichier, <fichier>.sig
# contient la signature Ed25519 (base64) de « nom\nversion\nempreinte SHA-256\n », vérifiée par l'application avant
# toute mise à jour (opentoolbox/updater.py) ; <fichier>.sig, l'ancien format « nom\nempreinte\n », reste publié
# pour les versions ≤ 1.10.6 déjà installées. Écrit aussi SHA256SUMS.txt.
#   OTB_SIGNING_KEY=<clé privée PEM> sh packaging/sign_release.sh <dossier> <version>
set -eu
DIR="$1"
VERSION="${2#v}"
case "$VERSION" in [0-9]*.[0-9]*) ;; *) echo "version attendue (1.2.3 ou v1.2.3) : « $VERSION »" >&2; exit 1 ;; esac
[ -n "${OTB_SIGNING_KEY:-}" ] || { echo "clé de signature absente (secret OTB_SIGNING_KEY) : publication refusée" >&2; exit 1; }
KEY=$(mktemp)
trap 'rm -f "$KEY" "$KEY.msg" "$KEY.bin"' EXIT
printf '%s\n' "$OTB_SIGNING_KEY" > "$KEY"
# la clé doit correspondre à la clé publique intégrée à l'application : sinon aucune mise à jour ne serait acceptée
PUB=$(openssl pkey -in "$KEY" -pubout -outform DER | tail -c 32 | base64 -w0)
grep -q "PUBLIC_KEY = \"$PUB\"" "$(dirname "$0")/../opentoolbox/updater.py" || {
  echo "la clé de signature ne correspond pas à PUBLIC_KEY (opentoolbox/updater.py)" >&2; exit 1; }
cd "$DIR"
: > SHA256SUMS.txt
for f in *; do
  case "$f" in *.sig|*.sig2|SHA256SUMS.txt) continue ;; esac
  sha=$(sha256sum "$f" | cut -d' ' -f1)
  printf '%s  %s\n' "$sha" "$f" >> SHA256SUMS.txt
  printf '%s\n%s\n' "$f" "$sha" > "$KEY.msg"
  openssl pkeyutl -sign -inkey "$KEY" -rawin -in "$KEY.msg" -out "$KEY.bin"
  openssl pkeyutl -verify -inkey "$KEY" -rawin -in "$KEY.msg" -sigfile "$KEY.bin" >/dev/null  # contrôle
  base64 -w0 "$KEY.bin" > "$f.sig"
  printf '%s\n%s\n%s\n' "$f" "$VERSION" "$sha" > "$KEY.msg"
  openssl pkeyutl -sign -inkey "$KEY" -rawin -in "$KEY.msg" -out "$KEY.bin"
  openssl pkeyutl -verify -inkey "$KEY" -rawin -in "$KEY.msg" -sigfile "$KEY.bin" >/dev/null
  base64 -w0 "$KEY.bin" > "$f.sig2"
  echo "signé : $f"
done
