#!/usr/bin/env bash
# Installe OpenToolbox pour l'utilisateur courant (~/.local), avec raccourci dans le menu des applications.
#   ./install_linux.sh          → installe la version compilée (dist/OpenToolbox) si elle existe, sinon la version Python
#   ./install_linux.sh --remove → désinstalle
set -euo pipefail
cd "$(dirname "$0")"
APPDIR="$HOME/.local/share/opentoolbox"
BIN="$HOME/.local/bin/opentoolbox"
DESKTOP="$HOME/.local/share/applications/opentoolbox.desktop"
ICON="$HOME/.local/share/icons/hicolor/256x256/apps/opentoolbox.png"
if [ "${1:-}" = "--remove" ]; then
  rm -rf "$APPDIR" "$BIN" "$DESKTOP" "$ICON"; echo "Désinstallé."; exit 0
fi
mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"
if [ -x dist/OpenToolbox/OpenToolbox ]; then
  rm -rf "$APPDIR"; cp -r dist/OpenToolbox "$APPDIR"
  ln -sf "$APPDIR/OpenToolbox" "$BIN"
else
  [ -d .venv ] || { echo "Lancez d'abord ./build_linux.sh (ou créez .venv)"; exit 1; }
  printf '#!/bin/sh\nexec "%s/.venv/bin/python" -m opentoolbox "$@"\n' "$PWD" > "$BIN"; chmod +x "$BIN"
fi
cp opentoolbox/assets/icon.png "$ICON"
sed "s|@EXEC@|$BIN|" packaging/opentoolbox.desktop > "$DESKTOP"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "Installé : lancez « OpenToolbox » depuis le menu, ou la commande opentoolbox."
