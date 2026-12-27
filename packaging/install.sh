#!/bin/sh
# Ajoute OpenToolbox au menu des applications, pour l'utilisateur courant (sans sudo).
#   ./install.sh            installe (copie dans ~/.local/share/opentoolbox)
#   ./install.sh --remove   désinstalle
set -e
: "${HOME:?Dossier personnel introuvable}"
HERE=$(cd "$(dirname "$0")" && pwd)
APPDIR="$HOME/.local/share/opentoolbox"
BIN="$HOME/.local/bin/opentoolbox"
DESKTOP="$HOME/.local/share/applications/opentoolbox.desktop"
ICON="$HOME/.local/share/icons/hicolor/256x256/apps/opentoolbox.png"
if [ "${1:-}" = "--remove" ]; then
  rm -rf "$APPDIR"
  rm -f "$BIN" "$DESKTOP" "$ICON"
  echo "OpenToolbox est désinstallé."
  exit 0
fi
mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"
if [ "$HERE" != "$APPDIR" ]; then
  rm -rf "$APPDIR"
  cp -r "$HERE" "$APPDIR"
fi
ln -sfT "$APPDIR/OpenToolbox" "$BIN"
cp "$APPDIR/_internal/assets/icon.png" "$ICON"
escaped=$(printf '%s' "$BIN" | sed 's/\\/\\\\\\\\/g; s/["$`]/\\\\&/g; s/%/%%/g')
cat > "$DESKTOP" <<DESK
[Desktop Entry]
Type=Application
Name=OpenToolbox
GenericName=Boîte à outils
Comment=PDF, images, vidéo, audio, documents, texte et fichiers
Exec="$escaped" %F
Icon=opentoolbox
Terminal=false
Categories=Utility;Office;AudioVideo;Graphics;
Keywords=pdf;image;video;audio;convert;compress;toolbox;
MimeType=application/pdf;
StartupWMClass=opentoolbox
DESK
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "OpenToolbox est installé : lancez-le depuis le menu des applications."
