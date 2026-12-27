#!/usr/bin/env bash
# Installe OpenToolbox pour l'utilisateur courant (~/.local), avec raccourci dans le menu des applications.
#   ./install_linux.sh          → installe la version compilée (dist/OpenToolbox) si elle existe, sinon la version Python
#   ./install_linux.sh --remove → désinstalle
set -euo pipefail
cd "$(dirname "$0")"
: "${HOME:?Dossier personnel introuvable}"
APPDIR="$HOME/.local/share/opentoolbox"
BIN="$HOME/.local/bin/opentoolbox"
DESKTOP="$HOME/.local/share/applications/opentoolbox.desktop"
ICON="$HOME/.local/share/icons/hicolor/256x256/apps/opentoolbox.png"
if [ "${1:-}" = "--remove" ]; then
  rm -rf "$APPDIR"
  rm -f "$BIN" "$DESKTOP" "$ICON"; echo "Désinstallé."; exit 0
fi
mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"
if [ -x dist/OpenToolbox/OpenToolbox ]; then
  rm -rf "$APPDIR"; cp -r dist/OpenToolbox "$APPDIR"
  ln -sfT "$APPDIR/OpenToolbox" "$BIN"
else
  [ -x .venv/bin/python ] || { echo "Créez .venv et installez OpenToolbox (voir README.md)."; exit 1; }
  # Le lanceur précédent peut être un lien vers la version compilée. Remplacer le lien sans écrire dans sa cible.
  launcher=$(mktemp "$BIN.XXXXXX")
  trap 'rm -f "$launcher"' EXIT
  printf '#!/bin/bash\nexec %q -m opentoolbox "$@"\n' "$PWD/.venv/bin/python" > "$launcher"
  chmod 755 "$launcher"
  mv -fT "$launcher" "$BIN"
fi
cp opentoolbox/assets/icon.png "$ICON"
escaped=$(printf '%s' "$BIN" | sed 's/\\/\\\\\\\\/g; s/["$`]/\\\\&/g; s/%/%%/g; s/[\\&|]/\\&/g')
sed "s|@EXEC@|\"$escaped\"|" packaging/opentoolbox.desktop > "$DESKTOP"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "Installé : lancez « OpenToolbox » depuis le menu, ou la commande opentoolbox."
