#!/usr/bin/env bash
# Construit OpenToolbox pour Linux (dist/OpenToolbox/) et l'archive dist/OpenToolbox-linux-x86_64.tar.gz
set -euo pipefail
cd "$(dirname "$0")"
if command -v uv >/dev/null; then
  [ -d .venv ] || uv venv .venv
  uv pip install --python .venv/bin/python -e ".[build,heic]"
else
  [ -d .venv ] || python3 -m venv .venv
  .venv/bin/pip install -e ".[build,heic]"
fi
.venv/bin/pyinstaller --noconfirm --clean opentoolbox.spec
# intègre FFmpeg, 7-Zip et l'OCR français/anglais (./build_linux.sh --light pour s'en passer)
[ "${1:-}" = "--light" ] || .venv/bin/python packaging/vendor.py dist/OpenToolbox
install -m 755 packaging/install.sh dist/OpenToolbox/install.sh
tar -C dist -czf "dist/OpenToolbox-linux-$(uname -m).tar.gz" OpenToolbox
echo "OK : dist/OpenToolbox/OpenToolbox  (installer dans le menu : ./install_linux.sh)"
