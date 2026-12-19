#!/bin/bash
# Build a local Finder app. Select the host explicitly. Both use the same Python runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -sm)" == "Darwin arm64" ]] || { echo "Use an Apple Silicon Mac." >&2; exit 1; }

tauri=false
speech=false
for arg in "$@"; do
  case "$arg" in
    --tauri) tauri=true ;;
    --pipecat) speech=true ;;
    *) echo "Usage: scripts/package-mac.sh [--tauri] [--pipecat]" >&2; exit 1 ;;
  esac
done
[[ -f web/dist/index.html && -f engine/main.py ]] || {
  echo "Build the web app and check engine/main.py first." >&2; exit 1;
}
python=${HOOT_PYTHON:-.venv/bin/python}
[[ -x "$python" ]] || { echo "Set HOOT_PYTHON to a Python 3.12 virtual environment executable." >&2; exit 1; }

mkdir -p build
stage=$(mktemp -d "$PWD/build/.Hootorial.XXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/Hootorial.app"
bundle="$app/Contents"
resources="$bundle/Resources"
mkdir -p "$bundle/MacOS" "$resources"
cp native/Info.plist "$bundle/"
/usr/libexec/PlistBuddy -c "Merge src-tauri/Info.plist" "$bundle/Info.plist"
plutil -lint "$bundle/Info.plist"
cp src-tauri/icons/icon.icns "$resources/"
cp LICENSE "$resources/Hootorial-code-LICENSE.txt"
cp THIRD_PARTY.md "$resources/"

if $tauri; then
  export MACOSX_DEPLOYMENT_TARGET=14.0
  export CARGO_TARGET_DIR="$PWD/src-tauri/target"
  cargo build --manifest-path src-tauri/Cargo.toml --release
  cp "$CARGO_TARGET_DIR/release/hootorial" "$bundle/MacOS/Hootorial"
else
  cp native/bridge.js native/window.js "$resources/"
  rsync -r --exclude='.*' --exclude='*.map' --exclude='*.json' web/dist/ "$resources/web/"
  scripts/compile-swift.sh app "$bundle/MacOS/Hootorial"
fi

set -- "$resources/runtime"
if $speech; then set -- "$@" --pipecat; fi
"$python" -IB scripts/package-runtime.py "$@"
xattr -cr "$app"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --deep --strict "$app"
if [[ -e build/Hootorial.app ]]; then mv build/Hootorial.app "$stage/previous.app"; fi
mv "$app" build/Hootorial.app
echo "$PWD/build/Hootorial.app"
