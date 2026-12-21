#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -s)" == Darwin ]] || { echo "Build on macOS with native Python." >&2; exit 1; }
version="${1:-0.1.0}"
python="${OPTICRAFT_PYTHON:-.venv/bin/python}"
"$python" packaging/generate_icon.py
"$python" -m PyInstaller --clean --noconfirm packaging/OpticraftStudio.spec
mkdir -p build release
stage="$(mktemp -d "$PWD/build/dmg.XXXXXX")"
for name in OpticraftStudio OpticraftDLCEditor; do
    app="dist/$name.app"
    "$app/Contents/MacOS/$name" --check-bundle
    codesign --verify --deep --strict "$app"
    ditto "$app" "$stage/$name.app"
done
"$python" packaging/resources.py "$stage/OpticraftStudio Resources"
ln -s /Applications "$stage/Applications"
image="release/OpticraftStudio-$version-$(uname -m).dmg"
hdiutil create -volname "OpticraftStudio $version" -srcfolder "$stage" -format UDZO -ov "$image"
hdiutil verify "$image"
shasum -a 256 "$image" > "$image.sha256"
