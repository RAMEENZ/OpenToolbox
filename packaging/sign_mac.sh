#!/bin/sh
# Signature « ad hoc » de OpenToolbox.app après l'intégration des composants (sans compte Apple Developer).
# Sur Mac Apple Silicon, tout programme doit être signé, au moins ad hoc. Usage : sh packaging/sign_mac.sh dist/OpenToolbox.app
set -e
APP="$1"
RES="$APP/Contents/Resources"
[ -d "$RES/bin" ] || { echo "composants absents : lancez d'abord packaging/vendor.py $APP" >&2; exit 1; }
# LibreOffice allégé (dictionnaires retirés) : sa signature d'origine ne correspond plus, on le re-signe
if [ -d "$RES/libreoffice/LibreOffice.app" ]; then
  codesign --force --deep --sign - "$RES/libreoffice/LibreOffice.app"
fi
# FFmpeg et 7-Zip : on garde la signature de leur auteur, on signe seulement ce qui ne l'est pas
for f in "$RES"/bin/*; do
  codesign --verify "$f" 2>/dev/null || codesign --force --sign - "$f"
done
codesign --force --sign - "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
