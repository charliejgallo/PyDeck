#!/bin/bash
# Builds PyDeck.app into dist/ and a zip of it to share. Usage: ./build_app.sh
set -euo pipefail
cd "$(dirname "$0")"

PY=.venv/bin/python

if [ ! -x "$PY" ]; then
    echo "▸ No venv yet, creating one…"
    PYTHON=$(command -v python3.13 || command -v python3.12 || command -v python3)
    "$PYTHON" -m venv .venv
    .venv/bin/pip install --quiet --upgrade pip
    .venv/bin/pip install --quiet -r requirements.txt pyinstaller
fi

echo "▸ Drawing the icons…"
$PY make_icon.py

echo "▸ Packaging with PyInstaller…"
# The project may live in a synced folder (Dropbox, iCloud): while it syncs,
# `rm -rf dist` can fail with "Directory not empty". A mv is atomic, so the old
# folder is moved aside first and only then deleted.
rm -rf build
if [ -d dist ]; then
    OLD=".dist-old-$$"
    mv dist "$OLD"
    rm -rf "$OLD" || echo "  (could not delete $OLD — remove it by hand)"
fi
.venv/bin/pyinstaller PyDeck.spec --noconfirm --log-level WARN

echo "▸ Signing (ad hoc)…"
codesign --force --deep --sign - dist/PyDeck.app

echo "▸ Zipping it to share…"
ditto -c -k --keepParent dist/PyDeck.app dist/PyDeck-macOS.zip

SIZE=$(du -sh dist/PyDeck.app | cut -f1)
echo "✓ Done: dist/PyDeck.app ($SIZE) and dist/PyDeck-macOS.zip"
echo "  To install it:  cp -R dist/PyDeck.app /Applications/"
